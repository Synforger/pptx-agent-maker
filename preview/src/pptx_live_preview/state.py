"""Watch decks and keep their rendered state.

単一デッキは「デッキが 1 枚だけの集合」として同じ型で扱う。かつては単一用と
フォルダ用に状態・画面・応答・起動が別々にあり、頁差分のような細かい処理が
2 箇所に複製されていた。
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import sys
import threading
import traceback
import unicodedata
from collections.abc import Iterable, Sequence
import time
from concurrent.futures import CancelledError, ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import notes as notes_mod
from . import outline as outline_mod
from .cache import DeckCache, cache_root, deck_key, digest, private_cache_root
from .converter import to_pdf
from .pages import page_keys, plan_reuse, stub_deck
from .rebuild_queue import RebuildQueue
from .render import (ALBUM, DEFAULT_DPI, RENDERER, THUMB_DPI, ProfilePool, RenderError, SlideNumbering, album_pages,
                     prepare_deck, rasterize, read_album, read_numbering)

# 同時に走らせる soffice の数。変換は 1 本あたり CPU 1 コアと数百 MB を使うので、
# デッキ数ぶん無制限に起動するとフォルダが育ったときにマシンごと詰まる。
MAX_RENDER_WORKERS = 4

# LibreOffice のプロファイル置き場。デッキの絵と同じくプロセスの寿命から切り離す
# (= 使い回さないと 1 本ごとに初期化の分だけ遅い、理由は render.ProfilePool)。
PROFILES = ProfilePool(lambda: private_cache_root() / "_libreoffice", MAX_RENDER_WORKERS)

#: Where decks are converted: under the cache, a folder a conversion, named after the process and this start of it.
#: ⚠ **`exec` and SIGKILL run no clean-up**, so the folder of a conversion they cut off stays (= a copy of the deck
#: and its PDF, tens of MB); a start removes the ones no running start uses (`work_root`).
WORK_FOLDER = "_work"
_THIS_START = secrets.token_hex(4)
_WORK_NAME = re.compile(r"work-(\d+)-([0-9a-f]+)-")
_swept: set[Path] = set()
_sweep_lock = threading.Lock()


def work_root() -> Path:
    """The folder conversions work in, rid of what earlier starts left there the first time it is asked for."""
    root = private_cache_root() / WORK_FOLDER
    with _sweep_lock:
        if root not in _swept:
            root.mkdir(parents=True, exist_ok=True)
            for folder in root.iterdir():
                if folder.is_dir() and _is_left(folder.name):
                    shutil.rmtree(folder, ignore_errors=True)
            _swept.add(root)
    return root


def _is_left(name: str) -> bool:
    """Whether a work folder belongs to a start that runs no more (= a name of another form is left alone).

    ⚠ **The same process number can be an earlier start of this process**, which replaced itself with `exec`.
    """
    found = _WORK_NAME.match(name)
    if found is None:
        return False
    pid, start = int(found.group(1)), found.group(2)
    if pid == os.getpid():
        return start != _THIS_START
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:  # a process of another user runs under that number
        return False
    return False


class DeckState:
    """Render state for one .pptx (mtime-watched, rerendered only on change)."""

    def __init__(self, pptx: Path, dpi: int = DEFAULT_DPI, cache_dir: Path | None = None) -> None:
        self.pptx = pptx
        self.dpi = dpi
        self.cache = DeckCache(cache_dir or (private_cache_root() / deck_key(pptx)))
        self.error: str | None = None
        self.last_ms = 0
        self.notes: list[str] = []
        self.outline = outline_mod.Outline()
        # 通知用の単調増加カウンタ。キャッシュの版とは別物で、こちらは「画面を
        # 描き直す必要がある変化が起きた」ことだけを表す。
        self.version = 0
        self._last_mtime = 0.0
        self._pending_mtime: float | None = None
        # One conversion of this deck at a time, and at most one more asked for while it runs
        self._turn = threading.Condition()
        self._is_rendering = False
        self._is_asked_again = False
        self._is_rebuild_asked = False
        self.cond = threading.Condition()
        # 前回の実行が焼いた絵はキャッシュに残っている。起動直後から見えるように
        # ここで拾っておく (= 再起動のたびに全頁を焼き直して待つ、が消える)。
        if self.cache.current is not None:
            self.notes = self._notes()
            self.outline = self._outline()

    @property
    def is_album(self) -> bool:
        return self.pptx.suffix == ALBUM

    def _notes(self) -> list[str]:
        """The notes under each page: the speaker notes of a deck, the notes an album writes."""
        if self.is_album:
            try:
                return [note for _, note in read_album(self.pptx)]
            except OSError:
                return []
        return notes_mod.extract(self.pptx)

    def _outline(self) -> outline_mod.Outline:
        """The titles, kickers, sections and tree of a deck; an album has none of them."""
        return outline_mod.Outline() if self.is_album else outline_mod.read(self.pptx)

    @property
    def slides(self) -> int:
        cur = self.cache.current
        return len(cur.pages) if cur else 0

    def rerender_if_stale(self, force: bool = False, rebuild: bool = False) -> bool:
        """Rerender iff the file settled at a new mtime (or force=True).

        書き込み途中のデッキを掴まないよう、新しい mtime を 1 度見ただけでは描かず、
        次の巡回でも同じ値なら「書き終わった」とみなして描く。ビルダーが数十 MB の
        zip を書いている最中に読むと、壊れた入力で render error が出て
        次の巡回まで表示が化ける。

        force は落ち着き待ちを飛ばすだけ (= 起動時と手動)。キャッシュに同じ中身の
        絵があれば描き直さない。rebuild だけがキャッシュを無視して焼き直す。

        ⚠ **One conversion of a deck at a time, whoever asks** (= the watch, a page opened, the refresh button).
        A request that comes while the deck converts only asks for one more round and returns False at once; the
        running call draws that round from the deck as it is then. A deck has one conversion running and at most
        one waiting, however often it is saved or asked for.
        """
        try:
            mtime = self.pptx.stat().st_mtime
        except FileNotFoundError:
            return False
        with self._turn:
            if not force:
                if mtime == self._last_mtime:
                    self._pending_mtime = None
                    return False
                if mtime != self._pending_mtime:
                    self._pending_mtime = mtime  # 書き込み中かもしれない、次の巡回で確かめる
                    return False
            self._last_mtime = mtime
            self._pending_mtime = None
            if self._is_rendering:
                self._is_asked_again = True
                self._is_rebuild_asked = self._is_rebuild_asked or rebuild
                return False
            self._is_rendering = True

        changed = False
        try:
            while True:
                changed = self._render_round(rebuild) or changed
                with self._turn:
                    try:
                        mtime = self.pptx.stat().st_mtime
                    except FileNotFoundError:
                        self._is_asked_again = False
                    if not self._is_asked_again:
                        # Let go in the same hold that saw no request, so none comes between and is lost
                        self._is_rendering = False
                        self._is_rebuild_asked = False
                        self._turn.notify_all()
                        return changed
                    rebuild, self._is_asked_again, self._is_rebuild_asked = self._is_rebuild_asked, False, False
                    self._last_mtime = mtime  # this round reads the deck as it is now
        except BaseException:
            with self._turn:
                self._is_rendering = False
                self._is_asked_again = self._is_rebuild_asked = False
                self._turn.notify_all()
            raise

    def wait_while_rendering(self) -> None:
        """Return once no conversion of this deck is running."""
        with self._turn:
            self._turn.wait_for(lambda: not self._is_rendering)

    def _render_round(self, rebuild: bool) -> bool:
        """Draw the deck once, keep how long it took, and wake the page when something it shows changed."""
        start = time.monotonic()
        changed = self._render_once(rebuild)
        self.last_ms = int((time.monotonic() - start) * 1000)
        if changed:
            with self.cond:
                self.version += 1
                self.cond.notify_all()
        return changed

    def _render_once(self, rebuild: bool) -> bool:
        """Return True when something the browser can see actually changed; a deck that goes meanwhile is skipped.

        ⚠ **A builder that replaces a deck, or a folder that is cleaned, takes the file away between two steps of a
        drawing.** That is no failure of the deck and no cause for a traceback: one line says it, and the deck is
        drawn when it is back. A file that is not the deck (= the converter) keeps its traceback.
        """
        try:
            return self._render_source(rebuild)
        except FileNotFoundError:
            if self.pptx.exists():
                raise
            print(f"deck gone while rendering: {self.pptx.stem}", file=sys.stderr)
            self._last_mtime = 0.0  # a deck that is back at the time it went is still one to draw
            return False

    def _render_source(self, rebuild: bool) -> bool:
        try:
            # 解像度も判定材料に混ぜる。デッキが同じでも焼く細かさを変えたら
            # 焼き直さないと、キャッシュに古い粗さの絵が残ったままになる。
            source = f"{digest(self.pptx.read_bytes())}@{self.dpi}/{THUMB_DPI}/r{RENDERER}"
        except OSError as exc:
            return self._fail(f"cannot read deck: {exc}")

        # 中身が前回と同じなら、最も重い LibreOffice の変換ごと飛ばす。更新時刻
        # だけが動く吐き直しと、プロセスの再起動が、どちらもここで止まる。
        if not rebuild and self.cache.matches_source(source):
            return self._clear_error()

        with TemporaryDirectory(prefix=f"work-{os.getpid()}-{_THIS_START}-", dir=work_root()) as tmp:
            work = Path(tmp)
            try:
                if self.is_album:
                    raster = album_pages(self.pptx, work)
                    numbers, hidden = self._numbering(len(raster.pages))
                    self.cache.adopt(source, raster.pages, raster.thumbs, numbers=numbers, hidden=hidden)
                else:
                    self._draw_deck(source, work, rebuild)
            except RenderError as exc:
                return self._fail(str(exc))
        self.notes = self._notes()
        self.outline = self._outline()
        self.error = None
        return True

    def _draw_deck(self, source: str, work: Path, rebuild: bool) -> None:
        """Draw the deck, only the pages whose picture is not already in the store unless `rebuild`, and record it.

        A page whose key is one the deck had when it was last drawn keeps that picture; the others are drawn from a
        deck in which they are the only pages that are not empty. Where that cannot be done, every page is drawn.
        """
        numbering = read_numbering(self.pptx)
        prepared = prepare_deck(self.pptx, work / "prepared")
        keys = None if numbering is None else page_keys(prepared, numbering, self._drawing)
        current = self.cache.current
        plan = None
        if keys is not None and not rebuild and current is not None and current.keys:
            plan = plan_reuse(keys, current.keys, current.pages, self.cache.has_picture)
        if plan is None or not plan.kept:
            self._draw_every_page(source, work, keys)
            return
        if plan.drawn:
            try:
                drawn = self._draw_pages(work, prepared, numbering, plan.drawn)
            except RenderError:  # a deck of empty pages that cannot be drawn: draw the deck itself, and tell if that fails too
                self._draw_every_page(source, work, keys)
                return
        else:
            drawn = {}
        numbers, hidden = self._numbering(len(keys))
        self.cache.adopt_partly(source, len(keys), drawn, plan.kept, numbers=numbers, hidden=hidden, keys=keys)

    def _draw_every_page(self, source: str, work: Path, keys: tuple[str | None, ...] | None) -> None:
        with PROFILES.lease() as profile:
            pdf = to_pdf(self.pptx, work, profile)
        raster = rasterize(pdf, work, self.dpi)
        numbers, hidden = self._numbering(len(raster.pages))
        self.cache.adopt(source, raster.pages, raster.thumbs, numbers=numbers, hidden=hidden,
                         keys=keys if keys is not None and len(keys) == len(raster.pages) else ())

    def _draw_pages(self, work: Path, prepared: Path, numbering: SlideNumbering, positions: tuple[int, ...]
                    ) -> dict[int, tuple[Path, Path | None]]:
        """Draw the pages at `positions` from a copy of the deck in which every other page is empty."""
        folder = work / "partial"
        partial = stub_deck(prepared, numbering.parts, set(positions), folder / self.pptx.name)
        if partial is None:
            raise RenderError("a deck of the pages that changed cannot be made")
        with PROFILES.lease() as profile:
            pdf = to_pdf(partial, folder, profile)
        raster = rasterize(pdf, work, self.dpi, pages=positions, expected=len(numbering.parts))
        return {position: (raster.pages[index], raster.thumbs[index]) for index, position in enumerate(positions)}

    @property
    def _drawing(self) -> str:
        """What a picture is drawn with: the resolutions and the way of drawing (= what a page's key includes)."""
        return f"{self.dpi}/{THUMB_DPI}/r{RENDERER}"

    def _numbering(self, count: int) -> tuple[tuple[int, ...], tuple[bool, ...]]:
        """The number each of `count` drawn pages prints, and whether it is hidden.

        写真の束は資料ではないので位置の通し番号。資料は PowerPoint が刷る番号 (= 開始 + 位置 - 1)。
        読めない時と頁数が合わない時 (= 頁の札を誤らせるより位置で数える方がまし) も位置の通し番号。
        """
        numbering = None if self.is_album else read_numbering(self.pptx)
        if numbering is None or len(numbering.numbers) != count:
            return tuple(range(1, count + 1)), (False,) * count
        return numbering.numbers, numbering.hidden

    def _fail(self, message: str) -> bool:
        had = self.error
        self.error = message
        return had != message  # 同じ失敗の繰り返しでは画面を叩き起こさない

    def _clear_error(self) -> bool:
        if self.error is None:
            return False
        self.error = None
        return True

    def summary(self) -> dict:
        """Light payload for the deck list (no per-page data)."""
        cur = self.cache.current
        return {
            "name": self.pptx.stem,
            # 画面が資料の名前として見せる物 (= 1 頁目の題。隠した頁でも 1 頁目。無ければ空で、file 名を見せる)
            "title": self.outline.titles[0].strip() if self.outline.titles else "",
            "slides": self.slides,
            "error": self.error,
            "version": self.version,
            "last_ms": self.last_ms,
            "last_rendered_at": cur.at if cur else 0.0,
            # 覚えが無い時に「一番新しく触ったデッキ」を開くため (= 作業中の回はふつう最新)
            "modified": self.pptx.stat().st_mtime if self.pptx.exists() else 0.0,
        }

    def detail(self) -> dict:
        """Full payload for the deck being viewed."""
        cur = self.cache.current
        pages = list(cur.pages) if cur else []
        # 古い索引 (= 札の情報を持たない) は位置の通し番号で出す。RENDERER の版が上がれば焼き直される
        known = cur is not None and len(cur.numbers) == len(pages) == len(cur.hidden)
        return {
            **self.summary(),
            "pages": pages,
            "numbers": list(cur.numbers) if known else list(range(1, len(pages) + 1)),
            "hidden": list(cur.hidden) if known else [False] * len(pages),
            "notes": (self.notes + [""] * len(pages))[:len(pages)],
            "titles": _fitted(self.outline.titles, len(pages)),
            "kickers": _fitted(self.outline.kickers, len(pages)),
            "sections": [asdict(s) for s in self.outline.sections if s.first < len(pages)],
            "tree": outline_mod.fitted_tree(self.outline.tree, len(pages)),
        }


def _fitted(texts: Sequence[str], count: int) -> list[str]:
    """`texts` cut or padded with empty strings to exactly `count`, so an index into a page is an index into it."""
    return ([*texts] + [""] * count)[:count]


def _composed(names: Iterable[str]) -> frozenset[str]:
    """Names in the composed Unicode form (NFC), the form a listed file name is compared in.

    A file name with voiced kana can be stored decomposed (NFD) while the project's settings hold
    the composed form, and the two strings differ though they name one file.
    """
    return frozenset(unicodedata.normalize("NFC", name) for name in names)


class DeckSet:
    """One or many decks behind a single watch loop and a single event stream.

    Single lock guards deck add/remove/rerender so the watcher thread and the
    HTTP handlers never see a half-updated dict. `version` bumps on any deck-list
    change or any deck rerender, so one event stream drives both "a new deck
    appeared" and "the open deck changed".
    """

    def __init__(self, source: Path, dpi: int = DEFAULT_DPI,
                 skip: Iterable[str] = ()) -> None:
        self.source = source
        self.is_folder = source.is_dir()
        self.title = source.name if self.is_folder else source.stem
        self.dpi = dpi
        #: 見張らない stem (= 焼いた成果ではない pptx が folder に在る場合)
        self.skip = _composed(skip)
        #: この案件を読めなかった理由 (= 画面の帯に出す。読めている間は None)
        self.problem: str | None = None
        self.lock = threading.Lock()
        self.cond = threading.Condition(self.lock)
        self.decks: dict[str, DeckState] = {}
        self.version = 0
        #: Set when the set is closed; `watch` ends when it sees it
        self.closed = threading.Event()
        # 0.5 秒ごとの巡回のたびに pool を作って捨てないよう、1 個を使い回す
        self._pool = ThreadPoolExecutor(max_workers=MAX_RENDER_WORKERS)
        self._rebuilds = RebuildQueue(lambda: self.rescan_and_rerender(force=True, rebuild=True))

    def close(self) -> None:
        """Stop drawing: the watch ends, and a round asked for after this does nothing. Closing twice is fine.

        A conversion that is running ends by itself; the ones waiting for a worker are dropped.
        """
        self.closed.set()
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _discover(self) -> list[Path]:
        if not self.is_folder:
            return [self.source] if self.source.exists() else []
        return sorted(
            p for pattern in ("*.pptx", f"*{ALBUM}") for p in self.source.glob(pattern)
            if not p.name.startswith("~$")  # PowerPoint lock file
            and unicodedata.normalize("NFC", p.stem) not in self.skip
        )

    def rescan_and_rerender(self, force: bool = False, rebuild: bool = False) -> None:
        """force skips the settle wait (= startup); rebuild ignores the store (= refresh button)."""
        if self.closed.is_set():
            return
        with self.lock:
            found = self._discover()
            names = {p.stem for p in found}
            for name in list(self.decks):
                if name not in names:
                    del self.decks[name]
                    self._bump_locked()
            for pptx in found:
                if pptx.stem not in self.decks:
                    self.decks[pptx.stem] = DeckState(pptx, self.dpi)
                    self._bump_locked()
            decks = list(self.decks.values())
        # 各デッキの soffice 変換は重い (数十秒/本) 上に無関係な I/O 待ちなので、
        # デッキ間は並列 (GIL は subprocess 待ちでは問題にならない)。ただし同時本数は
        # 抑える (= 1 本あたり CPU 1 コアと数百 MB、無制限だとフォルダが育つと詰まる)。
        try:
            list(self._pool.map(lambda deck: self._rerender_one(deck, force, rebuild), decks))
        except (RuntimeError, CancelledError):  # `close` shut the pool down under this round: that is its end
            if not self.closed.is_set():
                raise

    def redraw(self, deck: DeckState) -> None:
        """Draw one deck as its file is now, and return once that is done, whoever does the drawing."""
        self._rerender_one(deck, force=True, rebuild=False)
        deck.wait_while_rendering()

    def announce(self) -> None:
        """Tell every open page that something it shows has changed."""
        with self.lock:
            self._bump_locked()

    def request_rebuild(self) -> None:
        """Have every deck redrawn without the store, joining a request already waiting."""
        self._rebuilds.add()

    def _bump_locked(self) -> None:
        """version を進めて待機中の event stream を起こす (= lock 保持中に呼ぶ)。"""
        self.version += 1
        self.cond.notify_all()

    def _rerender_one(self, deck: DeckState, force: bool, rebuild: bool) -> None:
        try:
            changed = deck.rerender_if_stale(force=force, rebuild=rebuild)
        except Exception as exc:  # 1 本の想定外の失敗は、その資料の失敗として画面に出し、ほかの資料は描く
            traceback.print_exc()
            changed = deck._fail(f"render failed: {exc!r}")
        if changed:
            with self.lock:
                self._bump_locked()

    def set_problem(self, problem: str | None, skip: Iterable[str]) -> None:
        """Say why the project could not be read (None once it can), and what to leave out."""
        with self.lock:
            if problem == self.problem and _composed(skip) == self.skip:
                return
            self.problem = problem
            self.skip = _composed(skip)
            self._bump_locked()  # 帯の出し入れも画面への変化として届ける

    def deck_names(self) -> list[str]:
        with self.lock:
            return sorted(self.decks)

    def deck(self, name: str) -> DeckState | None:
        with self.lock:
            return self.decks.get(name)

    def summaries(self) -> list[dict]:
        with self.lock:
            return [self.decks[n].summary() for n in sorted(self.decks)]


def watch(deckset: DeckSet | Switchboard, interval: float = 0.5) -> None:
    """Draw what changed in `deckset` every `interval` seconds, until it is closed."""
    while not deckset.closed.is_set():
        try:
            deckset.rescan_and_rerender()
        except Exception:  # 巡回 1 回の失敗で見張りを止めない (= 止まると、組み直しても画面が古いまま残る)
            if deckset.closed.is_set():
                break
            traceback.print_exc()
        deckset.closed.wait(interval)


class Opened:
    """What was last opened: the project, and the deck in each (kept across restarts).

    ⚠ **開き直すと別のデッキが出る、を止める。**以前は URL の末尾 (`#w2`) か一覧の先頭を
    出していたので、ブックマークの URL が古い回を指したまま、作業中の回に戻るたびに選び直す
    ことになった。覚えるのは server の側 (= スマホで開いても Mac で開いても同じ物が出る)。
    """

    def __init__(self, path: Path | None = None) -> None:
        self._in_cache = path is None
        self.path = path or cache_root() / "_opened.json"
        self._lock = threading.Lock()

    def _read(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _write(self, data: dict) -> None:
        if self._in_cache:
            private_cache_root()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        staged = self.path.with_suffix(".tmp")
        staged.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        staged.replace(self.path)

    def deck(self, project: str) -> str | None:
        return self._read().get("decks", {}).get(project)

    def remember_deck(self, project: str, deck: str) -> None:
        with self._lock:
            data = self._read()
            data.setdefault("decks", {})[project] = deck
            self._write(data)

    def project(self) -> str | None:
        return self._read().get("project")

    def remember_project(self, project: str) -> None:
        with self._lock:
            data = self._read()
            data["project"] = project
            self._write(data)


class Nothing(DeckSet):
    """What the page shows while there is no project to choose from: no decks, and why, in the band on top."""

    TITLE = "nothing to show yet"

    def __init__(self, dpi: int = DEFAULT_DPI) -> None:
        super().__init__(Path(os.devnull), dpi)
        self.title = self.TITLE

    def _discover(self) -> list[Path]:
        return []


class Switchboard:
    """Several projects behind one page, one of them looked at.

    画面と server は 1 つの `DeckSet` を相手にする作りなので、ここはその顔をしたまま、
    中身を選んだ案件へ差し替える。描くのは選んだ案件だけ (= 全案件を起動時に焼くと重い)。

    ⚠ **画面への通知は、今の案件の待ち合わせをそのまま使う。**切り替えたら古い方の待ち手を
    起こし、新しい方へ乗り換えさせる (= 起こさないと、次の keep-alive まで画面が変わらない)。
    """

    #: 一覧を探し直す間隔の下限 (= 画面が一覧を取りに来るたびに folder を歩かない)
    REDISCOVER_SECONDS = 2.0

    def __init__(self, projects: dict[str, DeckSet], first: str | None = None, *,
                 discover=None, dpi: int = DEFAULT_DPI, opened: Opened | None = None,
                 waiting=None) -> None:
        """`discover` は名前 → (folder, 一覧から外す名前) を返す (= 在れば一覧を探し直す)。
        `waiting` は、見せる案件が 1 つも無い理由を返す (= 画面の上の帯に出す)。

        ⚠ **新しい案件は再起動なしで欄に出す。**常駐の画面は止めないので、`init` した案件が
        出てこないと、見るために再起動が要ることになる。

        ⚠ **案件が 1 つも無くても起きている。**案件の無い機械の常駐が起動を断ると、launchd が起こし
        直しては落ちる。空の間は `Nothing` を見せ、最初の案件が見つかった時にそれへ切り替える。
        """
        self.closed = threading.Event()
        self._projects = dict(projects)
        self.opened = opened or Opened()
        self._nothing = Nothing(dpi)
        self._waiting = waiting
        self._name: str | None = None
        self._choose(first)
        self._switches = 0
        self._discover = discover
        self._dpi = dpi
        self._looked = 0.0
        self._seen: dict[str, float] = {}   # 画面が最後に見に来た時刻 (= 見張る相手)
        self._drawn: set[str] = set()       # 一度でも描き始めた物

    def _choose(self, first: str | None = None) -> None:
        """Look at `first`, else the one last chosen, else the first by name (= none while there are none)."""
        if first is None:
            first = self.opened.project()  # 再起動しても、最後に選んだ物から始める
        if not self._projects:
            self._name = None
            self._nothing.set_problem(self._waiting() if self._waiting else None, ())
            return
        self._name = first if first in self._projects else sorted(self._projects)[0]

    def __getattr__(self, name):  # 画面と server が触る残りは、今の案件のもの
        return getattr(self.active, name)

    @property
    def active(self) -> DeckSet:
        return self._nothing if self._name is None else self._projects[self._name]

    @property
    def cond(self) -> threading.Condition:
        return self.active.cond

    @property
    def version(self) -> int:
        # 案件を替えたことも「変化」として画面に届ける (= 版が戻ると画面は描き直さない)
        return self._switches * 1_000_000 + self.active.version

    #: 画面が最後に見に来てからこの秒数のあいだは、選ばれていない案件も見張り続ける
    #: (= 発表用に 1 案件へ絞った画面は既定の案件でなくても、file を直せば描き直される)
    WATCH_SECONDS = 600.0

    def get(self, name: str | None) -> DeckSet:
        """The decks of `name`, starting to draw them the first time they are asked for."""
        if name is None:  # 案件が 1 つも無い間
            return self._nothing
        decks = self._projects[name]
        self._seen[name] = time.monotonic()
        if name not in self._drawn:
            self._drawn.add(name)
            threading.Thread(target=decks.rescan_and_rerender, kwargs={"force": True},
                             daemon=True).start()
        return decks

    def close(self) -> None:
        """Close every project, and the empty page: the watch ends and nothing is drawn after this."""
        self.closed.set()
        for decks in [*self._projects.values(), self._nothing]:
            decks.close()

    def rescan_and_rerender(self, force: bool = False, rebuild: bool = False) -> None:
        """Keep the default project, and every project looked at lately, up to date."""
        if self.closed.is_set():
            return
        if self._name is None:  # 空の画面は通知を待つだけで一覧を取りに来ないので、巡回が探し直す
            self._rediscover()
        now = time.monotonic()
        watched = {name for name, at in self._seen.items()
                   if now - at < self.WATCH_SECONDS and name in self._projects}
        if self._name is not None:
            watched.add(self._name)
        self._drawn.update(watched)
        for name in sorted(watched):
            self._projects[name].rescan_and_rerender(force=force, rebuild=rebuild)

    def projects(self) -> list[str]:
        self._rediscover()
        return sorted(self._projects)

    def problems(self) -> dict[str, str]:
        """Name → why it could not be read, for the projects that could not be."""
        return {name: decks.problem for name, decks in sorted(self._projects.items())
                if decks.problem}

    def _rediscover(self) -> None:
        if self._discover is None or self.closed.is_set() or time.monotonic() - self._looked < self.REDISCOVER_SECONDS:
            return
        self._looked = time.monotonic()
        found = self._discover()
        for name, offer in found.items():
            folder, skip, *rest = offer
            problem = rest[0] if rest else None
            decks = self._projects.get(name)
            if decks is None:
                decks = self._projects[name] = DeckSet(Path(folder), self._dpi, skip=skip)
            # ⚠ **読めなかった案件が読めるようになったら、帯を消して外す名前も戻す** (= 欄に
            # 残したまま理由を出すので、直った後も同じ DeckSet が使われ続ける)
            decks.set_problem(problem, skip)
        for name in list(self._projects):
            if name not in found and name != self._name:  # 今見ている物は外さない
                del self._projects[name]
        if self._name is None:
            self._choose()
            if self._name is not None:  # 最初の案件が出た (= 空の画面を起こして乗り換えさせる)
                self._switches += 1
                with self._nothing.cond:
                    self._nothing.version += 1
                    self._nothing.cond.notify_all()

    @property
    def project(self) -> str | None:
        return self._name

    def select(self, name: str) -> None:
        """Switch to `name` at once; drawing its decks is left to the caller.

        ⚠ **切り替えと描くことを分ける。**描き終えてから切り替えていた間は、画面が
        一覧を取り直した時にまだ前の案件で、選ぶ欄も頁数も前のまま残った。
        """
        if name not in self._projects:
            raise KeyError(name)
        self.opened.remember_project(name)
        if name == self._name:
            return
        previous = self.active
        self._name = name
        self._switches += 1
        with previous.cond:
            previous.cond.notify_all()
