"""Taking what a person changed in PowerPoint back into the manifest.

**人が触るのは PowerPoint で、その差分を manifest に戻すのはエージェントの仕事。**
取り込みを人に残すと、直した版と manifest の 2 つが真値になり、次の build が
どちらかを消す。ここは頁ごとに、直しの種類で写し方を決める:

- **文言だけ** ― 型で組んだ頁は宣言の値そのものを直す (= 値が 1 か所に 1 度だけ在るとき)。
  それ以外は `replace` に足す (= 前の置換の行き先を直したのなら、その対を直す)
- **絵だけ** (= 複製・持ち込みの頁) ― 新しい絵を `assets/<回>/` に取り出し、`pictures` に書く
- **それ以外** (= 位置・大きさ・書式、新しい場所の文字、足した図形) ― manifest では書けない。
  その頁は**人が整えた版を正とし**、控えた手直し版からの `import` に切り替える
- **足した頁**は、その位置に手直し版からの `import` を差し込む。**消した頁**は manifest から消す

取り込んだ頁と、人の手を通って直されなかった頁 (= `kept`) は、1 頁 1 行で `.pptx-agent-maker/reviews.jsonl` に残す (= `history.py`)。直す前の版 (= 道具が
最後に焼いた版) は取り込みの最後に手直し版で上書きされるので、手直し版の控えの隣に `-built` を付けて写す。

⚠ **書く前に焼き直して、手直し版と全頁の文言と絵が一致することを確かめる。**1 か所でも
違えば 1 file も書かずに止める (= 取り込んだつもりで直しが消える、を作らない)。
"""

from __future__ import annotations

import difflib
import os
import posixpath
import re
import shutil
import tempfile
import tomllib
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from lxml import etree

from ..._common.page_label import page_label
from ..._common.slide import first_slide_number, read
from ..._common.archive import Archive
from ..._common.xml_part import load_part_text
from ...deck.pages.swap import NS, pictures
from ...project.files.manifest import Manifest, ManifestError
from ...project.files.recipes import dump, page_block_end, toml_key
from .fold import keep_safe
from ..diff.compare import page_changes
from ..history import record
from ..ledger import last_machine_build, remember, touched_by_hand

#: グラフの部品を読む時の名前空間 (= `c:` はグラフの部品、`r:` は頁の中の関係の id)
_CHART_NS = {**NS, "c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}

#: 形を比べる前に落とすもの (= 保存のたびに PowerPoint が書き換える印と、文言そのもの)
_UNSHAPE = (
    (re.compile(r"(<a:t\b[^>]*(?<!/)>).*?(</a:t>)", re.S), r"\1\2"),
    (re.compile(r'\s(?:dirty|err|lang|altLang|smtClean|smtId|noProof|bmk)="[^"]*"'), ""),
    (re.compile(r'\bid="\d+"'), 'id="#"'),
    (re.compile(r'name="([^"\d]+)\d+"'), r'name="\1#"'),
    (re.compile(r'r:(embed|link|id)="[^"]*"'), r'r:\1=""'),
    (re.compile(r"<(a|p):extLst>.*?</\1:extLst>", re.S), ""),
    (re.compile(r"<a:endParaRPr\b[^>]*/>"), ""),
    (re.compile(r"<a:endParaRPr\b.*?</a:endParaRPr>", re.S), ""),
)


class ApplyError(ValueError):
    """The edit cannot be taken in without losing some of it."""


@dataclass
class Applied:
    """What was done to each page, for the person to read."""

    manifest: Path | None = None
    kept_at: Path | None = None
    notes: list[str] = field(default_factory=list)
    #: 取り込んだ頁ごとの記録の行 (= `history.record` が書く。資料・時刻・前後の版は書く時に足す)
    rows: list[dict] = field(default_factory=list)
    recorded_at: Path | None = None


@dataclass(frozen=True)
class _Page:
    texts: tuple[str, ...]
    shape: str
    pictures: tuple[bytes, ...]
    picture_names: tuple[str, ...]
    #: 頁が持つグラフ (`ppt/charts/chartN.xml`) の、系列ごとの名・項目・数と、題 (= グラフの題・軸の題) の文。頁に現れる順
    charts: tuple[tuple, ...] = ()


def apply(workspace, deck_name: str) -> Applied:
    """Fold a hand-edited deck back into the manifest that builds it."""
    edited = workspace.out(deck_name if deck_name.endswith(".pptx") else f"{deck_name}.pptx")
    if not touched_by_hand(edited):
        raise ApplyError(f"{edited.name} is as the toolkit built it — nothing to take in")
    reference = last_machine_build(edited)
    if reference is None:
        raise ApplyError(f"there is no copy of what the toolkit last built as {edited.name}")
    manifest_path = _manifest_for(workspace, edited.name)
    manifest = Manifest.load(manifest_path)
    raw_pages = tomllib.loads(manifest_path.read_text(encoding="utf-8")).get("pages", [])

    result = Applied(manifest=manifest_path)
    shelved = keep_safe(edited)
    result.kept_at = shelved
    shelf = shelved.relative_to(workspace.root).as_posix()

    ours, theirs = _pages(reference), _pages(shelved)
    #: 人は刷られた番号で頁を言う。元の版の頁と手直し版の頁は、それぞれの開始の番号で呼ぶ
    reference_first, edited_first = first_slide_number(reference), first_slide_number(shelved)
    if len(ours) != len(manifest.entries):
        raise ApplyError(
            f"{reference.name} has {len(ours)} pages but {manifest_path.name} has "
            f"{len(manifest.entries)} — the manifest changed since the deck was built")

    new_pages: list[dict | int] = []   # int = 元の頁をそのまま (= 番号は manifest の 0 始まり)
    written_assets: list[Path] = []
    matcher = difflib.SequenceMatcher(None, [p.texts for p in ours], [p.texts for p in theirs],
                                      autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        pairs = list(zip(range(i1, i2), range(j1, j2)))
        for i, j in pairs:
            new_pages.append(_take(i, j, ours[i], theirs[j], raw_pages[i], manifest,
                                   workspace, shelf, written_assets, result,
                                   reference_first=reference_first, edited_first=edited_first))
        for i in range(i1 + len(pairs), i2):
            result.notes.append(f"{page_label(i + 1, reference_first)}: removed in PowerPoint — dropped from the manifest")
            result.rows.append(_row("removed", ours[i], None, i, None, reference_first, edited_first))
        for j in range(j1 + len(pairs), j2):
            new_pages.append({"kind": "import", "deck": shelf, "page": j + 1,
                              "why": "PowerPoint で足された頁"})
            result.notes.append(f"{page_label(j + 1, edited_first)} (edited): added in PowerPoint — imported as it is")
            result.rows.append(_row("added", None, theirs[j], None, j, reference_first, edited_first))

    text = manifest_path.read_text(encoding="utf-8")
    rewritten = _rewrite(text, new_pages)
    staged = workspace.root / f".{manifest_path.stem}.applying.toml"
    try:
        staged.write_text(rewritten, encoding="utf-8")
        _verify(workspace, staged, shelved, assets=manifest.assets, first_number=edited_first)
        os.replace(staged, manifest_path)
    except Exception:
        for path in written_assets:
            path.unlink(missing_ok=True)
        raise
    finally:
        staged.unlink(missing_ok=True)
    # 直す前の版は、次の remember で手直し版に上書きされる。前後を並べて見られるよう、控えの隣に写す
    before = shelved.with_name(f"{shelved.stem}-built{shelved.suffix}")
    shutil.copy2(reference, before)
    common = {"at": datetime.now().astimezone().isoformat(timespec="seconds"), "deck": edited.name,
              "manifest": manifest_path.name, "before": before.relative_to(workspace.root).as_posix(),
              "after": shelf}
    result.recorded_at = record(edited, [{**common, **row} for row in result.rows])
    # 手直し版を「最後に焼いた版」として覚える (= 次の build は、同じ中身で焼き直して上書きできる。
    # 開いている PowerPoint の file にはここで書かない)
    remember(edited)
    return result


def _take(i, j, old: _Page, new: _Page, raw: dict, manifest: Manifest, workspace,
          shelf: str, written: list[Path], result: Applied, *, reference_first: int, edited_first: int):
    """One page: unchanged, a text or picture change written into its entry, or the edited page."""
    entry = manifest.entries[i]
    page = page_label(i + 1, reference_first)
    if (old.texts == new.texts and old.shape == new.shape and old.pictures == new.pictures
            and old.charts == new.charts):
        result.rows.append(_row("kept", old, new, i, j, reference_first, edited_first))
        return i
    row = _row("", old, new, i, j, reference_first, edited_first)
    # グラフの部品が違う頁は、文言や絵の写しでは直しを運べない (= 値は宣言の `series.values` に在る)
    same_shape = (old.shape == new.shape and len(old.pictures) == len(new.pictures)
                  and old.charts == new.charts)

    if same_shape and old.pictures == new.pictures and len(old.texts) == len(new.texts):
        changed = [(a, b) for a, b in zip(old.texts, new.texts) if a != b]
        updated = _text_into(dict(raw), entry.kind, changed)
        if updated is not None:
            result.notes.append(f"{page}: {len(changed)} words changed — written into the manifest")
            result.rows.append({**row, "how": "words"})
            return updated

    if same_shape and old.texts == new.texts and raw.get("kind") in ("copy", "import"):
        names = []
        folder = workspace.assets / manifest.assets
        folder.mkdir(parents=True, exist_ok=True)
        for n, (data, original) in enumerate(zip(new.pictures, new.picture_names), start=1):
            name = f"{Path(manifest.out).stem}-p{i + 1}-{n}{Path(original).suffix.lower()}"
            (folder / name).write_bytes(data)
            written.append(folder / name)
            names.append(name)
        result.notes.append(f"{page}: pictures changed — {len(names)} taken into assets/{manifest.assets}/")
        result.rows.append({**row, "how": "pictures", "pictures": names})
        return {**raw, "pictures": names}

    what = ("a chart's numbers, position, size, format, or text in a new place"
            if old.charts != new.charts else "position, size, format, or text in a new place")
    result.notes.append(
        f"{page}: changed in a way the manifest cannot say ({what}) — now imported as it was "
        f"edited, from {shelf} {page_label(j + 1, edited_first)}")
    result.rows.append({**row, "how": "edited"})
    return {"kind": "import", "deck": shelf, "page": j + 1, "why": "PowerPoint で整えた頁"}


def _row(how: str, old: _Page | None, new: _Page | None, i: int | None, j: int | None,
         reference_first: int, edited_first: int) -> dict:
    """One page's line of the record: where it stands in each version, and its words before and after.

    `how` は取り込み方 (= `words` 文言を manifest へ / `pictures` 絵を素材へ / `edited` 直した版の頁を持ち込む /
    `added` 足した頁 / `removed` 消した頁 / `kept` 人の手を通って直されなかった頁 = 良いと読める頁の候補)。頁は 2 つの版それぞれの位置と、刷られた番号 (= 人が言う番号) で持つ。
    """
    words = page_changes((j if j is not None else i) + 1, list(old.texts if old else ()),
                         list(new.texts if new else ()))
    return {"how": how,
            "page": None if j is None else j + 1, "printed": None if j is None else edited_first + j,
            "built_page": None if i is None else i + 1,
            "built_printed": None if i is None else reference_first + i,
            "words": [[change.before, change.after] for change in words]}


def _text_into(raw: dict, kind: str, changed: list[tuple[str, str]]) -> dict | None:
    """The page's entry with each text change written in, or None when one cannot be."""
    if not changed:
        return None
    replace = [list(pair) for pair in raw.get("replace", [])]
    for before, after in changed:
        if kind == "declare" and _set_once(raw, before, after):
            continue
        for pair in replace:
            if pair[1] == before:  # 前の置換の行き先が直された → その対を直す
                pair[1] = after
                break
        else:
            if sum(1 for b, _a in changed if b == before) > 1:
                return None  # 同じ語が別々に直された (= 置換では書き分けられない)
            replace.append([before, after])
    if replace:
        raw["replace"] = replace
    return raw


def _set_once(raw: dict, before: str, after: str) -> bool:
    """Swap `before` for `after` where it is the whole of one value in the declaration, once."""
    found = []

    def walk(holder, key):
        value = holder[key]
        if isinstance(value, str) and value == before:
            found.append((holder, key))
        elif isinstance(value, list):
            for index in range(len(value)):
                walk(value, index)
        elif isinstance(value, dict):
            for inner in value:
                walk(value, inner)

    for key in raw:
        if key not in ("kind", "replace", "why", "recipe", "fill"):
            walk(raw, key)
    if len(found) != 1:
        return False
    holder, key = found[0]
    holder[key] = after
    return True


def _pages(deck: Path) -> list[_Page]:
    texts = [tuple(page.texts()) for page in read(deck)]
    order = Archive(deck.parent).order_of(deck)
    out = []
    with zipfile.ZipFile(deck) as archive:
        for number, slide in enumerate(order):
            xml = archive.read(f"ppt/slides/{slide}").decode("utf-8")
            shape = xml
            for pattern, repl in _UNSHAPE:
                shape = pattern.sub(repl, shape)
            try:
                rels = load_part_text(archive.read(f"ppt/slides/_rels/{slide}.rels"))
            except KeyError:
                rels = etree.fromstring(b"<Relationships/>")
            target = {r.get("Id"): r.get("Target", "") for r in rels}
            blobs, names = [], []
            for pic in pictures(load_part_text(xml.encode("utf-8"))):
                media = target.get(pic.find(".//a:blip", NS).get(f"{{{NS['r']}}}embed"), "")
                name = media.rsplit("/", 1)[-1]
                blobs.append(archive.read(f"ppt/media/{name}") if name else b"")
                names.append(name)
            charts = _chart_parts(archive, xml, target)
            out.append(_Page(texts[number], shape, tuple(blobs), tuple(names), charts))
    return out


def _chart_parts(archive: zipfile.ZipFile, slide_xml: str, target: dict[str, str]) -> tuple[tuple, ...]:
    """What the charts a slide shows hold that the declaration holds too: per chart, each series' name, categories and numbers, and the words of its titles (= the chart's and each axis's).

    書式 (色・線・軸・体裁) は宣言が持たず、PowerPoint は保存のたびに触っていないグラフも書き直す。
    部品の XML 全体を比べると、文を 1 字直しただけでグラフの在る頁が全部「直した」と読まれる。
    """
    out = []
    for chart in load_part_text(slide_xml.encode("utf-8")).iterfind(".//c:chart", _CHART_NS):
        name = posixpath.normpath(posixpath.join("ppt/slides", target.get(chart.get(f"{{{NS['r']}}}id"), "")))
        root = load_part_text(archive.read(name))
        series = tuple((_cached(one, "tx"), *(_cached(one, kind) for kind in _SERIES_NUMBERS))
                       for one in root.iterfind(".//c:ser", _CHART_NS))
        titles = tuple("".join(title.itertext()) for title in root.iterfind(".//c:title", _CHART_NS))
        out.append((series, titles))
    return tuple(out)


#: 系列が持つ、項目と数の並び (= 棒・折れ線・円は `cat` と `val`、散布図は `xVal` と `yVal`、泡は `bubbleSize` も)
_SERIES_NUMBERS = ("cat", "val", "xVal", "yVal", "bubbleSize")


def _cached(series, kind: str) -> tuple[str, ...]:
    """The values one series part (= its name `tx`, its `cat`, `val` ...) holds, in order (= empty when it has none)."""
    return tuple(value.text or "" for part in series.iterfind(f"c:{kind}", _CHART_NS)
                 for value in part.iterfind(".//c:v", _CHART_NS))


def _manifest_for(workspace, deck: str) -> Path:
    found = []
    for path in workspace.manifests():
        try:
            if Manifest.load(path).out == deck:
                found.append(path)
        except ManifestError:
            continue
    if len(found) != 1:
        raise ApplyError(f"{'no' if not found else 'more than one'} manifest builds {deck}")
    return found[0]


def _rewrite(text: str, pages: list[dict | int]) -> str:
    """The manifest with its pages replaced by `pages` (= an int keeps that page's block as it was)."""
    lines = text.splitlines(keepends=True)
    heads = [n for n, line in enumerate(lines) if line.strip() == "[[pages]]"]
    blocks = []
    for start in heads:
        blocks.append("".join(lines[start:page_block_end(lines, start)]))
    head = "".join(lines[:heads[0]]) if heads else text
    body = []
    for page in pages:
        if isinstance(page, int):
            block = blocks[page]
        else:
            block = "[[pages]]\n" + "".join(
                f"{toml_key(k)} = {dump(v)}\n" for k, v in
                sorted(page.items(), key=lambda kv: (kv[0] != "kind", 0))) + "\n"
        body.append(block if block.endswith("\n\n") or block.endswith("\n") else block + "\n")
    return head + "".join(body)


def _verify(workspace, staged: Path, edited: Path, *, assets: str, first_number: int = 1) -> None:
    """Build the staged manifest and compare it with the edited deck, page by page.

    ⚠ 仮の manifest は名前が違うので、素材の folder は元の manifest のものを渡す
    (= 渡さないと、仮の名前の folder を探して絵が見つからない)。
    """
    from dataclasses import replace as with_

    from ...deck.build import build

    manifest = with_(Manifest.load(staged), assets=assets)
    with tempfile.TemporaryDirectory() as scratch:
        built = build(workspace, with_(manifest, out=str(Path(scratch) / "check.pptx")))
        mine, theirs = _pages(built), _pages(edited)
        if len(mine) != len(theirs):
            raise ApplyError(f"taken in, the deck would have {len(mine)} pages and the edited "
                             f"one has {len(theirs)}; nothing was written")
        for number, (a, b) in enumerate(zip(mine, theirs), start=1):
            where = page_label(number, first_number)
            if a.texts != b.texts:
                raise ApplyError(_texts_apart(where, a.texts, b.texts))
            if a.pictures != b.pictures:
                raise ApplyError(f"{where} would not show the pictures it was edited to; "
                                 "nothing was written")
            if a.charts != b.charts:
                raise ApplyError(f"{where} would not show the charts it was edited to; "
                                 "nothing was written")


#: 食い違う文言を何本まで名指しするか (= 全部並べると長い頁で読めない)
_APART_SHOWN = 3


def _texts_apart(where: str, built: tuple[str, ...], edited: tuple[str, ...]) -> str:
    """Why the manifest, taken in, would not read as the edited page: what is missing, or what stands in the wrong place.

    ⚠ 語が足りない時と、語は揃っていて順が違う時で原因が違う。後者は同じ語が頁に 2 か所以上在り、
    置き換えが先に出る方にしか効かない形で、足りない語の一覧は空になる。
    """
    missing = [t for t in edited if t not in built][:_APART_SHOWN]
    if missing:
        return f"{where} would not read as it was edited (missing: {missing}); nothing was written"
    apart = [(number, was, now) for number, (was, now) in enumerate(zip(built, edited), start=1) if was != now]
    shown = "; ".join(f"text {number}: edited {now!r}, the manifest would build {was!r}"
                      for number, was, now in apart[:_APART_SHOWN])
    return (f"{where} would not read as it was edited: every word is there, but not in the same place "
            f"({shown}). The same words stand in more than one place and the manifest cannot tell them "
            "apart by where they stand, so an edit to a later one cannot be written; "
            "nothing was written")
