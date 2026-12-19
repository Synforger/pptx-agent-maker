"""Render a .pptx into per-slide JPEG images via LibreOffice + pdftoppm.

2 段構え: LibreOffice が pptx を PDF にし、pdftoppm がその PDF を頁ごとの JPEG
にする。

やり直しの要否は呼び手が .pptx の中身の hash で判断する。PDF の hash では
判断できない — LibreOffice は出力に作成日時を埋めるので、同じデッキから作った
PDF でも毎回バイトが変わる (= 実測で確認済み)。
"""

from __future__ import annotations

import fcntl
import functools
import os
import posixpath
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import zipfile
import zlib
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape, unescape

from .cache import cache_root
from .font_names import DeckFonts, deck_fonts, has_libreoffice_answer, search_names
from .platform_root import tool_folder

# 本画像の解像度。13.33 x 7.5 インチのスライドで 200dpi = 2667 x 1500 px になり、
# Retina で幅 1280px に置いたときの物理 2560px をちょうど満たす。110dpi (= 1467px) では
# 引き伸ばしになり、220dpi 以上は等倍を超えるので容量の払い損。
# 焼く時間の差は小さい (= 頁を分けて並列に焼くため)。
DEFAULT_DPI = 200

# 描き方の版。描く前に deck へ手を入れる処理 (= 頁番号の開始、隠した頁) を変えたら上げる。キャッシュは deck の
# 中身の hash で引くので、上げないと、前の描き方で焼いた絵が使われ続ける。
RENDERER = 4

# 頁一覧に並べる小さい絵の解像度。本画像を CSS で縮めると 100 頁ぶんの原寸を
# 読み込むことになるので、専用に低い解像度でもう一度焼く。PDF は既に手元に
# あるので追加コストはラスタライズ 1 回分だけ。こちらも Retina で潰れないよう
# 本画像と同じ考えで倍にしてある (= 854 x 480 px)。
THUMB_DPI = 64

# 頁を焼く並列度。pdftoppm は 1 プロセスで頁を順に処理するだけなので、頁範囲を
# 分けて同時に走らせると素直に速くなる (= 出力は同一)。
# デッキが同時に何本走っていても合計がこの数を超えないよう、pool は 1 つに集約する。
_RASTER_WORKERS = max(2, min(8, (os.cpu_count() or 4)))
_RASTER_POOL = ThreadPoolExecutor(max_workers=_RASTER_WORKERS)

# The deadline of one LibreOffice conversion: a floor, and more for each megabyte of the decks it converts.
# Measured on an 8-core Mac under a load average of 30 to 45, at the scheduling priority a LaunchAgent gets: a
# 5-page corpus deck (60 kB) took 41 to 89 s, and a 92-page deck of photographs built from the corpus (30 MB)
# took 238 s (= about 90 s, and 5 s a megabyte). Both are four times that, so a slow but working conversion on a
# busier machine finishes (= a 27 MB deck is given 900 s), and a stuck one is stopped instead of holding its
# profile for ever.
CONVERT_FLOOR_SECONDS = 4 * 90
CONVERT_SECONDS_PER_MB = 4 * 5
# How long a stopped conversion is given to end on SIGTERM before SIGKILL (= LibreOffice was seen to ignore SIGTERM).
STOP_GRACE_SECONDS = 5.0
# How often a conversion looks again at a profile that a conversion an earlier process left running still holds.
CLAIM_POLL_SECONDS = 1.0
# ⚠ **soffice runs under a shell that waits for it.** The lock of the profile is handed to the conversion's
# processes, and LibreOffice closes the files it inherits (= measured: the lock was free while it converted).
# The shell keeps it until soffice ends. `; exit $?` keeps the shell from replacing itself with soffice.
_HOLDER = ("/bin/sh", "-c", '"$@"; exit $?', "soffice-holder")


class RenderError(RuntimeError):
    """Raised when an external render step fails."""


@dataclass(frozen=True)
class Rasterized:
    """Freshly rendered images, still sitting in a scratch directory."""

    pages: list[Path]
    thumbs: list[Path]


def _resolve(name: str, extra: list[str]) -> str:
    found = shutil.which(name)
    if found:
        return found
    for candidate in extra:
        if Path(candidate).exists():
            return candidate
    raise RenderError(
        f"{name} not found on PATH. Install it (LibreOffice for soffice, "
        f"poppler for pdftoppm) and retry."
    )


def soffice_bin() -> str:
    return _resolve(
        "soffice",
        ["/Applications/LibreOffice.app/Contents/MacOS/soffice"],
    )


def pdftoppm_bin() -> str:
    return _resolve("pdftoppm", [])


def pdfinfo_bin() -> str:
    return _resolve("pdfinfo", [])


def xdg_environment(home: Path) -> dict[str, str] | None:
    """The environment that keeps a started command's cache, settings and data under `home`.

    Linux の LibreOffice (= その下の dconf・fontconfig) と poppler は、XDG の変数が無いと HOME 直下の
    `.cache` と `.config` に書く。器の根が渡された時は根の外へ書かない約束なので、置き場の下へ向ける。
    根が無い時は今まで通り環境を引き継ぐ (= None)。
    """
    if tool_folder("cache") is None:
        return None
    environment = dict(os.environ)
    for variable, leaf in (("XDG_CACHE_HOME", "cache"), ("XDG_CONFIG_HOME", "config"),
                           ("XDG_DATA_HOME", "data")):
        folder = home / leaf
        folder.mkdir(parents=True, exist_ok=True)
        environment[variable] = str(folder)
    return environment


#: Where macOS keeps the typefaces of the machine, the ones installed for every user and the user's own.
MACOS_FONT_FOLDERS = ("/System/Library/Fonts", "/Library/Fonts", "~/Library/Fonts")


def fontconfig_file(folder: Path) -> Path:
    """A fontconfig file that names the folders macOS keeps its typefaces in, written under `folder`.

    The fontconfig that ships inside LibreOffice for macOS looks for its settings under /usr/local/etc/fonts.
    Where that folder does not exist (a Mac with Homebrew under /opt/homebrew), it knows no folder of
    typefaces, finds only the ones LibreOffice carries, and draws Japanese and other scripts as empty boxes.
    """
    folder.mkdir(parents=True, exist_ok=True)
    folders = "".join(f"  <dir>{name}</dir>\n" for name in MACOS_FONT_FOLDERS)
    settings = folder / "fonts.conf"
    text = ('<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n<fontconfig>\n'
            f"{folders}  <cachedir>{folder / 'cache'}</cachedir>\n</fontconfig>\n")
    if not settings.is_file() or settings.read_text(encoding="utf-8") != text:
        settings.write_text(text, encoding="utf-8")
    return settings


_HIRAGINO_SANS = ("Hiragino Sans", "Hiragino Kaku Gothic ProN")
_HIRAGINO_MINCHO = ("Hiragino Mincho ProN", "Hiragino Mincho Pro")

#: The requested family → the families to draw it in, the first one the machine has. On macOS LibreOffice draws a
#: typeface the machine lacks in a different one for each process (= measured: a deck naming Meiryo, converted twice
#: on one profile, drew 9 pages of 9 differently in 7 pairs of 8). `write_font_substitutions` writes the choice into
#: the profile's replacement table, so every process draws the same. A requested family the machine has itself gets no
#: row. A name outside this table is not covered: the table matches whole names, so it has no "anything else" row.
FONT_SUBSTITUTES: dict[str, tuple[str, ...]] = {
    "Meiryo": _HIRAGINO_SANS,
    "Meiryo UI": _HIRAGINO_SANS,
    "Yu Gothic": ("YuGothic", *_HIRAGINO_SANS),
    "Yu Gothic UI": ("YuGothic", *_HIRAGINO_SANS),
    "Yu Mincho": ("YuMincho", *_HIRAGINO_MINCHO),
    "MS Gothic": _HIRAGINO_SANS,
    "MS PGothic": _HIRAGINO_SANS,
    "MS UI Gothic": _HIRAGINO_SANS,
    "MS Mincho": _HIRAGINO_MINCHO,
    "MS PMincho": _HIRAGINO_MINCHO,
}

#: The families a typeface the machine lacks is drawn in when `FONT_SUBSTITUTES` does not name it and LibreOffice has
#: no answer of its own: the first the machine has. A name some run draws East Asian text in goes to the first, a
#: name that only Latin or complex text uses to the second.
DEFAULT_EAST_ASIAN = _HIRAGINO_SANS
DEFAULT_LATIN = ("Arial", "Helvetica")

#: Where LibreOffice keeps the user's replacement table of typefaces, in the profile's settings file.
SUBSTITUTION_PATH = "/org.openoffice.Office.Common/Font/Substitution"
_REGISTRY_HEAD = ('<?xml version="1.0" encoding="UTF-8"?>\n<oor:items xmlns:oor="http://openoffice.org/2001/registry" '
                  'xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">\n')
_REGISTRY_TAIL = "</oor:items>\n"
_SUBSTITUTION_ITEM = re.compile(rf'<item oor:path="{re.escape(SUBSTITUTION_PATH)}(?:/[^"]*)?">.*?</item>\n?', re.DOTALL)


@functools.cache
def installed_families() -> frozenset[str] | None:
    """The typeface families this machine has, in lower case; None when `fc-list` is not here to say."""
    fc_list = shutil.which("fc-list")
    if fc_list is None:
        return None
    # Its cache goes where the platform keeps the tool's (= fontconfig writes under HOME when XDG_* is not set)
    done = subprocess.run([fc_list, ":", "family"], capture_output=True, text=True,
                          env=xdg_environment(cache_root() / "_fc-list-xdg"))
    if done.returncode != 0:
        return None
    names = (name.strip().lower() for line in done.stdout.splitlines() for name in line.split(","))
    return frozenset(name for name in names if name)


def font_substitution_rows(installed: frozenset[str] | None) -> dict[str, str]:
    """The `FONT_SUBSTITUTES` rows to write: each family the machine lacks, with the first candidate it has.

    `installed` None (= `fc-list` is not here) takes the first candidate, since every Mac has Hiragino.
    """
    rows: dict[str, str] = {}
    for face, candidates in FONT_SUBSTITUTES.items():
        if installed is not None and face.lower() in installed:
            continue
        chosen = next((name for name in candidates if installed is None or name.lower() in installed), None)
        if chosen is not None:
            rows[face] = chosen
    return rows


def _first_installed(candidates: Sequence[str], installed: frozenset[str]) -> str | None:
    return next((name for name in candidates if name.lower() in installed), None)


def deck_font_rows(fonts: DeckFonts, installed: frozenset[str] | None) -> dict[str, str]:
    """The rows for the typefaces `fonts` names that the machine lacks, `FONT_SUBSTITUTES` does not name, and
    LibreOffice has no answer for: `DEFAULT_EAST_ASIAN` for a name an East Asian run uses, else `DEFAULT_LATIN`.

    None `installed` (= `fc-list` is not here) gives no row, since a typeface the machine has cannot be told apart.
    """
    if installed is None:
        return {}
    named = {face.lower() for face in FONT_SUBSTITUTES}
    unknown = sorted(name for name in fonts.names if name.lower() not in installed and name.lower() not in named)
    if not unknown:
        return {}  # no name to ask LibreOffice about, so soffice is not looked for
    present = search_names(installed)
    try:
        soffice: str | None = soffice_bin()
    except RenderError:
        soffice = None  # LibreOffice の表を読めない機械では、表の答えは無いと読む
    rows: dict[str, str] = {}
    for name in unknown:
        if soffice is not None and has_libreoffice_answer(name, present, soffice):
            continue
        defaults = DEFAULT_EAST_ASIAN if name in fonts.east_asian else DEFAULT_LATIN
        chosen = _first_installed(defaults, installed)
        if chosen is not None:
            rows[name] = chosen
    return rows


def learned_font_rows(profile: Path) -> dict[str, str]:
    """The rows `deck_font_rows` put into the replacement table of `profile` earlier (= not those of `FONT_SUBSTITUTES`)."""
    settings = profile / "user" / "registrymodifications.xcu"
    text = settings.read_text(encoding="utf-8", errors="replace") if settings.is_file() else ""
    rows: dict[str, str] = {}
    for item in re.finditer(rf'<item oor:path="{re.escape(SUBSTITUTION_PATH)}/FontPairs">.*?</item>', text, re.DOTALL):
        values = {name: unescape(value) for name, value in
                  re.findall(r'<prop oor:name="(ReplaceFont|SubstituteFont)"[^>]*><value>([^<]*)</value>', item.group())}
        if values.keys() == {"ReplaceFont", "SubstituteFont"} and values["ReplaceFont"] not in FONT_SUBSTITUTES:
            rows[values["ReplaceFont"]] = values["SubstituteFont"]
    return rows


def new_font_rows(profile: Path, decks: Sequence[Path]) -> dict[str, str]:
    """The rows `decks` add to the replacement table of `profile`: names it has not met, and no other. None off macOS."""
    if sys.platform != "darwin":
        return {}
    learned = learned_font_rows(profile)
    installed = installed_families()
    rows: dict[str, str] = {}
    for deck in decks:
        rows |= deck_font_rows(deck_fonts(deck), installed)
    return {name: substitute for name, substitute in rows.items() if name not in learned}


def font_rows(profile: Path, decks: Sequence[Path] = ()) -> dict[str, str]:
    """The whole table of `profile`: `FONT_SUBSTITUTES`, the names met before, and those `decks` bring."""
    return {**new_font_rows(profile, decks), **learned_font_rows(profile), **font_substitution_rows(installed_families())}


def _registry_property(name: str, value: str) -> str:
    return f'<prop oor:name="{name}" oor:op="fuse"><value>{escape(value)}</value></prop>'


def _substitution_items(rows: dict[str, str]) -> str:
    """The settings-file items for the replacement table of `rows`, one `item` for each pair."""
    if not rows:
        return ""
    items = [f'<item oor:path="{SUBSTITUTION_PATH}">{_registry_property("Replacement", "true")}</item>\n']
    for index, (face, substitute) in enumerate(rows.items()):
        properties = "".join((_registry_property("ReplaceFont", face), _registry_property("SubstituteFont", substitute),
                              _registry_property("Always", "true"), _registry_property("OnScreenOnly", "false")))
        items.append(f'<item oor:path="{SUBSTITUTION_PATH}/FontPairs"><node oor:name="_{index}" oor:op="replace">'
                     f"{properties}</node></item>\n")
    return "".join(items)


def write_font_substitutions(profile: Path, rows: dict[str, str]) -> None:
    """Put `rows` (= requested family → family to draw it in) into the replacement table of `profile`.

    The table is applied to every conversion on the profile, so the family LibreOffice draws a missing typeface
    in no longer depends on the process. The rest of the settings file is kept as it is, and an earlier table is
    replaced. ⚠ **The file is edited as text**: reading it as XML and writing it back drops the `xmlns:xs`
    declaration that the `xs:string` of its attribute values refer to, and LibreOffice then throws the file away.
    The profile is held by the caller, so no other soffice reads or writes the file meanwhile.
    """
    settings = profile / "user" / "registrymodifications.xcu"
    text = settings.read_text(encoding="utf-8") if settings.is_file() else ""
    end = text.rfind(_REGISTRY_TAIL.strip())
    body = _SUBSTITUTION_ITEM.sub("", text[:end]) if end >= 0 else _REGISTRY_HEAD
    new_text = f"{body}{_substitution_items(rows)}{_REGISTRY_TAIL}"
    if new_text == text:
        return
    settings.parent.mkdir(parents=True, exist_ok=True)
    partial = settings.with_suffix(".xcu.tmp")
    partial.write_text(new_text, encoding="utf-8")
    os.replace(partial, settings)


def soffice_environment(profile: Path, decks: Sequence[Path] = ()) -> dict[str, str] | None:
    """The environment LibreOffice converts in: `xdg_environment`, and on macOS the typefaces of the machine.

    On macOS the replacement table of `profile` is also written: `FONT_SUBSTITUTES`, the names of `decks` it
    has not met (= these stay in the profile for later conversions), and those it met before. A `FONTCONFIG_FILE` the
    environment already names is kept. Elsewhere than macOS nothing is added, since LibreOffice there reads the
    system's own fontconfig settings.
    """
    environment = xdg_environment(profile.with_name(f"{profile.name}-xdg"))
    if sys.platform != "darwin":
        return environment
    write_font_substitutions(profile, font_rows(profile, decks))
    if "FONTCONFIG_FILE" in os.environ:
        return environment
    environment = environment if environment is not None else dict(os.environ)
    environment["FONTCONFIG_FILE"] = str(fontconfig_file(cache_root() / "_fontconfig"))
    return environment


def poppler_environment() -> dict[str, str] | None:
    """`xdg_environment` for pdfinfo and pdftoppm, which share one folder (= they only read fonts)."""
    return xdg_environment(cache_root() / "_poppler-xdg")


def page_count(pdf: Path) -> int:
    """How many pages the PDF has, so the work can be split across processes."""
    result = subprocess.run([pdfinfo_bin(), str(pdf)], capture_output=True, text=True,
                            env=poppler_environment())
    if result.returncode != 0:
        raise RenderError(f"pdfinfo failed: {result.stderr.strip()}")
    for line in result.stdout.splitlines():
        if line.startswith("Pages:"):
            return int(line.split()[1])
    raise RenderError("pdfinfo did not report a page count")


class ProfilePool:
    """Hands out LibreOffice user profiles, one per concurrent conversion.

    プロファイルは LibreOffice の設定と環境の下調べ (= 拡張の登録簿、GPU の能力
    判定) を置く場所で、無いと起動できない。作り直すと初期化に数秒かかるため
    使い回す (= 毎回捨てると、1 本ごとに初期化の分だけ遅い)。

    ただし 1 つのプロファイルを 2 つのプロセスが同時に掴むとロックがぶつかるので、
    同時実行数と同じ数だけ用意して貸し出す。GUI の LibreOffice とも別の場所に
    置く (= 普通に開いている裏で描画が走っても衝突しない)。

    ⚠ **The pool knows only the conversions of its own process.** A conversion that an earlier process left
    running (= the preview started itself again with `exec`, or was killed) still holds its profile, and a new
    pool lends that profile at once. `convert_to_pdfs` stops such a conversion on the profile's lock when its
    starter has ended or its deadline has passed, and waits for it otherwise.
    """

    def __init__(self, root: Callable[[], Path], size: int) -> None:
        # 置き場は借りる時に引く (= import の時に固定すると、後から渡された根や環境変数が効かない)
        self.root = root
        self._free: queue.Queue[int] = queue.Queue()
        for number in range(max(1, size)):
            self._free.put(number)

    @contextmanager
    def lease(self):
        number = self._free.get()
        try:
            profile = self.root() / f"profile-{number}"
            profile.parent.mkdir(parents=True, exist_ok=True)
            yield profile
        finally:
            self._free.put(number)


#: 読めない deck の例外。⚠ **書き直しの途中の deck は、目録が読めて部品を読む所で中身が尽きる**
#: (= EOFError、圧縮した部品なら zlib.error)。BadZipFile だけを拾うと、例外が見張りの thread まで抜けた
UNREADABLE = (zipfile.BadZipFile, KeyError, EOFError, zlib.error)

_FIRST_NUMBER = re.compile(rb'<p:presentation\b[^>]*\bfirstSlideNum="(-?\d+)"')
_SLIDE_IDS = re.compile(rb'<p:sldId\b[^>]*\br:id="([^"]+)"')
_RELATION = re.compile(rb'<Relationship\b[^>]*>')
_SLIDE_TAG = re.compile(rb'<p:sld\b[^>]*>')
_HIDDEN_ATTRIBUTE = re.compile(rb'\s+show="(?:0|false)"')
_NUMBER_FIELD = re.compile(rb'<a:fld\b[^>]*\btype="slidenum"[^>]*>(.*?)</a:fld>', re.S)
_RUN_PROPERTIES = re.compile(rb'<a:rPr\b[^>]*/>|<a:rPr\b.*?</a:rPr>', re.S)
_PAGE_NUMBER = re.compile(r"-(\d+)\.jpg$")


@dataclass(frozen=True)
class SlideNumbering:
    """What PowerPoint prints on each slide of a deck, in reading order.

    ``numbers`` は頁に刷られる番号 (= 開始 + 頁の位置 - 1。隠した頁も数に入れる)、``hidden`` は隠した
    頁か。``parts`` は各頁の部品の名前 (= 解けなかった頁は None)。
    """

    start: int
    parts: tuple[str | None, ...]
    numbers: tuple[int, ...]
    hidden: tuple[bool, ...]


def read_numbering(pptx: Path) -> SlideNumbering | None:
    """The numbers a deck's slides print, or None when the deck cannot be read as a zip of slides."""
    try:
        with zipfile.ZipFile(pptx) as deck:
            names = set(deck.namelist())
            presentation = deck.read("ppt/presentation.xml")
            relations = deck.read("ppt/_rels/presentation.xml.rels")
            first = _FIRST_NUMBER.search(presentation)
            start = int(first.group(1)) if first else 1
            targets = {}
            for relation in _RELATION.findall(relations):
                rid = re.search(rb'\bId="([^"]+)"', relation)
                target = re.search(rb'\bTarget="([^"]+)"', relation)
                if rid and target:
                    targets[rid.group(1)] = posixpath.normpath(
                        posixpath.join("ppt", target.group(1).decode()))
            parts = tuple(targets.get(rid) for rid in _SLIDE_IDS.findall(presentation))
            hidden = tuple(part in names and _is_hidden(deck, part) for part in parts)
    except UNREADABLE:
        return None
    return SlideNumbering(start=start, parts=parts,
                          numbers=tuple(start + position for position in range(len(parts))), hidden=hidden)


def _is_hidden(deck: zipfile.ZipFile, part: str) -> bool:
    tag = _SLIDE_TAG.search(deck.read(part))
    return bool(tag and _HIDDEN_ATTRIBUTE.search(tag.group(0)))


def numbered_as_powerpoint(pptx: Path, work_dir: Path) -> Path:
    """The deck to hand LibreOffice: a copy whose pages are numbered and counted as PowerPoint does.

    ⚠ **LibreOffice は頁番号の開始 (= presentation.xml の firstSlideNum) を読まない。**表紙に番号を
    付けない資料は開始を 0 にして表紙の次を 1 にするが、LibreOffice は表紙から数えて 2 と描くので、
    プレビューだけが PowerPoint と違う番号を見せる。開始が 1 以外の資料に限り、写しの中で各頁の
    頁番号の欄を、PowerPoint が出す数 (= 開始 + 頁の位置 - 1) の文字に置き換えてから渡す。
    レイアウトとマスターの欄は頁ごとに数が違うので置き換えない (= 頁に置いた欄だけが対象)。

    ⚠ **隠した頁 (= `show="0"`) は、LibreOffice の PDF には出ない。**後ろの頁の位置が詰まり、頁を
    位置で引く画面が PowerPoint の頁とずれる。隠した頁を持つ資料は、同じ写しの中で隠す印を外して
    渡す (= 隠した頁も絵になる。隠した頁かどうかは `read_numbering` が元の資料から読む)。
    """
    numbering = read_numbering(pptx)
    if numbering is None or (numbering.start == 1 and not any(numbering.hidden)):
        return pptx
    renumbered = {part: str(number).encode() for part, number in zip(numbering.parts, numbering.numbers)
                  if part and numbering.start != 1}
    unhidden = {part for part, hidden in zip(numbering.parts, numbering.hidden) if hidden}

    def literal(number: bytes):
        def run(field: re.Match) -> bytes:
            props = _RUN_PROPERTIES.search(field.group(1))
            return b"<a:r>" + (props.group(0) if props else b"") + b"<a:t>" + number + b"</a:t></a:r>"
        return run

    def shown(tag: re.Match) -> bytes:
        return _HIDDEN_ATTRIBUTE.sub(b"", tag.group(0))

    copy = work_dir / "numbered" / pptx.name
    copy.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(pptx) as deck, zipfile.ZipFile(copy, "w", zipfile.ZIP_DEFLATED) as out:
        for item in deck.infolist():
            data = deck.read(item)
            if item.filename in renumbered:
                data = _NUMBER_FIELD.sub(literal(renumbered[item.filename]), data)
            if item.filename in unhidden:
                data = _SLIDE_TAG.sub(shown, data, count=1)
            out.writestr(item, data)
    return copy


def to_pdf(pptx: Path, work_dir: Path, profile: Path) -> Path:
    """Convert ``pptx`` to a PDF inside ``work_dir``, using ``profile``."""
    return convert_to_pdfs([prepare_deck(pptx, work_dir)], work_dir, profile)[0]


def prepare_deck(pptx: Path, work_dir: Path) -> Path:
    """The file to hand LibreOffice for ``pptx``: the deck itself, or its copy numbered as PowerPoint prints it."""
    pptx = pptx.resolve()
    if not pptx.exists():
        raise RenderError(f"deck not found: {pptx}")
    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        pptx = numbered_as_powerpoint(pptx, work_dir)
    except UNREADABLE:
        pass  # 壊れた deck は LibreOffice に渡し、その失敗をそのまま画面へ出す (= 書きかけなら次の書き込みで描き直す)
    return pptx


def conversion_deadline(decks: list[Path]) -> float:
    """The seconds one LibreOffice conversion of `decks` is given before it is stopped."""
    megabytes = sum(deck.stat().st_size for deck in decks if deck.exists()) / 1_000_000
    return CONVERT_FLOOR_SECONDS + CONVERT_SECONDS_PER_MB * megabytes


def convert_to_pdfs(decks: list[Path], work_dir: Path, profile: Path) -> list[Path]:
    """Convert prepared decks in one LibreOffice process; their PDFs in the order given.

    ⚠ **PDF は資料の file 名で `work_dir` に並ぶ。**同じ名前の資料は後の物が上書きするので、呼び手が名前を分ける。

    ⚠ **Only one soffice on a profile at a time, across processes.** A second soffice on a profile in use hands
    its work to the first and ends with 0 and no PDF (= measured), so the conversion holds the profile's lock and
    waits out one an earlier process left running there. A conversion past `conversion_deadline` is stopped with
    every process it started, and fails with `RenderError`.

    ⚠ **On macOS this soffice shows a LibreOffice icon on the Dock and in the app switcher until it ends** (= LibreOffice
    tdf#113601: a headless soffice is still an application), and `--convert-to` has no way to hide it. Neither the
    preview nor `pages` and `compare` take this path by default: `Resident` keeps one soffice that has no icon, and
    comes here only as the fallback of `Spawned` (= `PPTX_LIVE_PREVIEW_CONVERTER=spawned`, or where no resident can be had).
    """
    deadline = conversion_deadline(decks)
    lock = _claim(profile)
    try:
        command = [*_HOLDER, soffice_bin(), "--headless", "--norestore", f"-env:UserInstallation=file://{profile}",
                   "--convert-to", "pdf", "--outdir", str(work_dir), *map(str, decks)]
        with _RUNNING.lock:
            if _RUNNING.is_stopping:
                raise RenderError("the preview is starting again; the deck is drawn once it has started")
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                # 1 つのプロファイルは 1 本の変換だけが借りる。その設定と cache もプロファイルごとに分ける
                env=soffice_environment(profile, decks),
                # A group of its own, so the shell, soffice and whatever soffice starts are stopped together
                start_new_session=True,
                pass_fds=(lock,),
            )
            _RUNNING.processes[process.pid] = process
        try:
            os.pwrite(lock, f"{process.pid} {time.time() + deadline:.0f}\n".encode(), 0)
            stdout, stderr = process.communicate(timeout=deadline)
        except subprocess.TimeoutExpired:
            _stop_groups([(process.pid, process)])
            process.communicate()
            raise RenderError(f"soffice did not finish within {deadline:.0f} s and was stopped") from None
        except BaseException:
            _stop_groups([(process.pid, process)])
            raise
        finally:
            with _RUNNING.lock:
                _RUNNING.processes.pop(process.pid, None)
    finally:
        os.close(lock)
    said = stderr.strip() or stdout.strip()
    if process.returncode != 0:
        raise RenderError(f"soffice failed: {said}")

    pdfs = [work_dir / f"{deck.stem}.pdf" for deck in decks]
    for pdf in pdfs:
        # 複数を渡すと、1 本が変換できなくても終わりの code は 0 になりうる
        if not pdf.exists():
            raise RenderError(f"expected pdf not produced: {pdf}" + (f" (soffice said: {said})" if said else ""))
    return pdfs


def _claim(profile: Path) -> int:
    """The profile's lock, held, once no conversion that an earlier process left running uses the profile.

    The lock file beside the profile holds the process group and the deadline of the conversion that holds it.
    Such a conversion is stopped when it is past its deadline or the process that started it has ended, and
    waited for otherwise.

    ⚠ **A conversion whose starter has ended draws for no one.** The preview is restarted by launchd (= SIGTERM to
    its own group) each time the platform's update pulls the toolkit, and a conversion runs in a session of its own,
    so it outlives the preview; its PDF goes to a work folder nobody reads. Waiting it out held the profile for up
    to the deadline (= 900 s for a 27 MB deck) while the deck that leased it stood still.
    """
    profile.parent.mkdir(parents=True, exist_ok=True)
    lock = os.open(profile.with_name(f"{profile.name}.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    while True:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            pass
        holder = os.pread(lock, 64, 0).split()
        # The holder's group cannot have gone while it holds the lock, so the number is not someone else's
        if len(holder) == 2 and (time.time() > int(holder[1]) or _orphaned(int(holder[0]))):
            _stop_groups([(int(holder[0]), None)])
        else:
            time.sleep(CLAIM_POLL_SECONDS)
    os.ftruncate(lock, 0)
    return lock


def _orphaned(group: int) -> bool:
    """Whether the shell that leads a conversion's group was left by the process that started it (= init took it)."""
    found = subprocess.run(["ps", "-o", "ppid=", "-p", str(group)], capture_output=True, text=True).stdout.strip()
    return found == "1"


#: What `killpg` raises when nothing of the group runs any more. ⚠ **macOS answers a group whose processes have
#: all ended but are not yet collected with EPERM** (= measured, for signal 0, SIGTERM and SIGKILL alike), not
#: ESRCH. The groups are sessions this preview started under its own user, so EPERM cannot mean someone else's.
_GROUP_GONE = (ProcessLookupError, PermissionError)


class _Running:
    """The conversions this process runs now, and whether it is stopping them to start again."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.processes: dict[int, subprocess.Popen] = {}
        self.is_stopping = False


_RUNNING = _Running()


@contextmanager
def conversions_stopped() -> Iterator[None]:
    """Stop every conversion this process runs, collect its shell, and start none until the block ends.

    For the moment before the process replaces itself with `os.execv`: what `exec` leaves running holds its profile
    and burns the machine with no one to wait for it, and its shell stays a zombie. The decks it was drawing fail,
    and the new start draws them again. The block ends only when `execv` did not replace the process.
    """
    with _RUNNING.lock:
        _RUNNING.is_stopping = True
        running = list(_RUNNING.processes.values())
    try:
        _stop_groups([(process.pid, process) for process in running])
        yield
    finally:
        with _RUNNING.lock:
            _RUNNING.is_stopping = False


def _stop_groups(groups: list[tuple[int, subprocess.Popen | None]]) -> None:
    """Stop every process of each group: SIGTERM, then SIGKILL to what is left after `STOP_GRACE_SECONDS`.

    A group is given with its shell's Popen when this process started it, so the shell is collected once it ends.
    """
    running = []
    for group, leader in groups:
        try:
            os.killpg(group, signal.SIGTERM)
            running.append((group, leader))
        except _GROUP_GONE:
            _collect(group, leader)
    end = time.monotonic() + STOP_GRACE_SECONDS
    while running and time.monotonic() < end:
        left = []
        for group, leader in running:
            _collect(group, leader)  # a shell not collected still counts as a member of its group
            try:
                os.killpg(group, 0)
                left.append((group, leader))
            except _GROUP_GONE:
                pass
        running = left
        if running:
            time.sleep(0.1)
    for group, _leader in running:
        try:
            os.killpg(group, signal.SIGKILL)
        except _GROUP_GONE:
            pass
    for group, leader in groups:
        if leader is not None:
            leader.wait()
        else:
            _collect(group, None)


def _collect(group: int, leader: subprocess.Popen | None) -> None:
    """Collect the group's shell if it has ended.

    ⚠ **A shell left by this process before it started itself again with `exec` is still its child**, though no
    Popen knows it.
    """
    if leader is not None:
        leader.poll()
        return
    try:
        os.waitpid(group, os.WNOHANG)
    except ChildProcessError:
        pass


def _slices(total: int, parts: int) -> list[tuple[int, int]]:
    """Split 1..total into at most `parts` contiguous page ranges."""
    parts = max(1, min(parts, total))
    size, extra = divmod(total, parts)
    out, start = [], 1
    for i in range(parts):
        span = size + (1 if i < extra else 0)
        out.append((start, start + span - 1))
        start += span
    return out


def _run_pdftoppm(pdf: Path, out_dir: Path, dpi: int, prefix: str,
                  first: int | None = None, last: int | None = None) -> None:
    # JPEG でなく PNG だと同じ DPI でもラスタライズが約 5 倍遅く、ファイルも約 2 倍
    # 重い (= 実測)。
    # スライドは表・図が主体で写真ノイズが少ないため q85 でも文字の可読性は劣化なし。
    cmd = [pdftoppm_bin(), "-jpeg", "-jpegopt", "quality=85", "-r", str(dpi)]
    if first is not None:
        cmd += ["-f", str(first), "-l", str(last)]
    cmd += [str(pdf), str(out_dir / prefix)]
    result = subprocess.run(cmd, capture_output=True, text=True, env=poppler_environment())
    if result.returncode != 0:
        raise RenderError(f"pdftoppm failed: {result.stderr.strip()}")


def _runs(wanted: Sequence[int]) -> list[tuple[int, int]]:
    """The pages counted from 0 in `wanted` (ascending) as ranges counted from 1, none longer than a worker's share."""
    size = max(1, -(-len(wanted) // _RASTER_WORKERS))
    runs: list[list[int]] = []
    for position in wanted:
        if runs and position == runs[-1][1] and runs[-1][1] - runs[-1][0] + 1 < size:
            runs[-1][1] = position + 1
        else:
            runs.append([position + 1, position + 1])
    return [(first, last) for first, last in runs]


def _rasterize(pdf: Path, out_dir: Path, dpi: int, prefix: str, total: int,
               wanted: Sequence[int] | None = None) -> list[Path]:
    """The pictures of the pages of `pdf`: all of them, or only the pages at the positions in `wanted` (= ascending)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    ranges = _slices(total, _RASTER_WORKERS) if wanted is None else _runs(wanted)
    if len(ranges) == 1 and wanted is None:
        _run_pdftoppm(pdf, out_dir, dpi, prefix)
    else:
        list(_RASTER_POOL.map(
            lambda r: _run_pdftoppm(pdf, out_dir, dpi, prefix, r[0], r[1]), ranges))
    if wanted is None:
        return sorted(out_dir.glob(f"{prefix}-*.jpg"))
    found = {int(match.group(1)): picture for picture in out_dir.glob(f"{prefix}-*.jpg")
             if (match := _PAGE_NUMBER.search(picture.name))}
    if any(position + 1 not in found for position in wanted):
        raise RenderError("pdftoppm produced no pages")
    return [found[position + 1] for position in wanted]


def rasterize(pdf: Path, work_dir: Path, dpi: int = DEFAULT_DPI, *, pages: Sequence[int] | None = None,
              expected: int | None = None) -> Rasterized:
    """Rasterise pages twice: full size for reading, small for the page list.

    Every page, or only the ones at the positions in `pages` (= counted from 0, answered in ascending order).
    `expected` is how many pages the pdf must have; a pdf that has another number is refused.
    """
    total = page_count(pdf)
    if total < 1:
        raise RenderError("the pdf has no pages")
    if expected is not None and total != expected:
        raise RenderError(f"the pdf has {total} pages, not the {expected} the deck has")
    wanted = None if pages is None else sorted(set(pages))
    if wanted and wanted[-1] >= total:
        raise RenderError("the pdf has fewer pages than were asked for")
    full = _rasterize(pdf, work_dir / "full", dpi, "page", total, wanted)
    thumbs = _rasterize(pdf, work_dir / "small", THUMB_DPI, "thumb", total, wanted)
    if not full and wanted != []:
        raise RenderError("pdftoppm produced no pages")
    return Rasterized(pages=full, thumbs=thumbs)


#: 絵の束の file の拡張子 (= 頁の絵を並べた一覧。焼かずにそのまま見せる)
ALBUM = ".album"
#: 絵の束の頁の長辺 (= 本画像と同じく Retina で 1280px 幅に置いて潰れない大きさ)
ALBUM_EDGE = 2560
#: 絵の束の頁一覧の小さい絵の長辺
ALBUM_THUMB_EDGE = 854


def read_album(album: Path) -> list[tuple[Path, str]]:
    """The pictures an album lists, each with the note written above it.

    形は再生リスト (= M3U) と同じ: 1 行に 1 つの絵の path (= 相対なら album の在る folder から)。
    ``#`` で始まる行は、次の絵の注記 (= 画面のノートの欄に出る)。空行は読み飛ばす。
    """
    found, note = [], []
    for line in album.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("#"):
            note.append(line.lstrip("#").strip())
            continue
        path = Path(line).expanduser()
        found.append((path if path.is_absolute() else album.parent / path, "\n".join(note)))
        note = []
    return found


def album_pages(album: Path, work_dir: Path) -> Rasterized:
    """An album's pictures as pages: scaled to the page and the list sizes when Pillow is there.

    ⚠ **焼かない。**絵はもう頁の形をしているので、LibreOffice を通さない。縮めるのは Pillow が在る時だけ
    (= このプレビューは標準のライブラリだけで動く)。無ければ JPEG の絵をそのまま使う。
    """
    listed = read_album(album)
    if not listed:
        raise RenderError(f"the album lists no pictures: {album.name}")
    missing = [str(path) for path, _ in listed if not path.is_file()]
    if missing:
        raise RenderError(f"the album names pictures that are not there: {', '.join(missing[:3])}")
    try:
        from PIL import Image
    except ImportError:  # pragma: no cover - depends on the environment
        Image = None
    pages, thumbs = work_dir / "full", work_dir / "small"
    pages.mkdir(parents=True, exist_ok=True)
    thumbs.mkdir(parents=True, exist_ok=True)
    out_pages, out_thumbs = [], []
    for number, (path, _) in enumerate(listed, 1):
        page, thumb = pages / f"page-{number:04d}.jpg", thumbs / f"thumb-{number:04d}.jpg"
        if Image is None:
            if path.suffix.lower() not in (".jpg", ".jpeg"):
                raise RenderError(f"{path.name}: only JPEG pictures can be shown without Pillow")
            shutil.copyfile(path, page)
            shutil.copyfile(path, thumb)
        else:
            with Image.open(path) as image:
                image = image.convert("RGB")
                for target, edge in ((page, ALBUM_EDGE), (thumb, ALBUM_THUMB_EDGE)):
                    copy = image.copy()
                    copy.thumbnail((edge, edge))
                    copy.save(target, "JPEG", quality=85)
        out_pages.append(page)
        out_thumbs.append(thumb)
    return Rasterized(pages=out_pages, thumbs=out_thumbs)
