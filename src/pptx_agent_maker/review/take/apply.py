"""Taking what a person changed in PowerPoint back into the manifest.

**人が触るのは PowerPoint で、その差分を manifest に戻すのはエージェントの仕事。**
取り込みを人に残すと、直した版と manifest の 2 つが真値になり、次の build が
どちらかを消す。ここは頁ごとに、直しの種類で写し方を決める:

- **文言だけ** ― 型で組んだ頁は宣言の値そのものを直す (= 値が 1 か所に 1 度だけ在るとき)。
  それ以外は `replace` に足す (= 前の置換の行き先を直したのなら、その対を直す)
- **絵だけ** (= 複製・持ち込みの頁) ― 新しい絵を `assets/<回>/` に取り出し、`pictures` に書く
- **`compose` で書いた頁は、直した図形の名前が言うマスの宣言の中で直す** (= `placed.py`)。文・絵・グラフの数・重ねた
  部品の位置と大きさが、そのマスの値に戻る。戻した頁は、書く前に焼き直し、図形の XML まで直した版と同じでなければ
  次の手 (= 人が整えた版を正にする) に回す。型で書いた頁 (`flow` など) は、図形の名前の道が展開した後の木の道で、
  書いた人の宣言と対応しないので、今までどおり頁の単位で探す
- **それ以外** (= 位置・大きさ・書式、新しい場所の文字、足した図形) ― manifest では書けない。
  その頁は**人が整えた版を正とし**、控えた手直し版からの `import` に切り替える
- **足した頁**は、その位置に手直し版からの `import` を差し込む。**消した頁**は manifest から消す

取り込んだ頁と、人の手を通って直されなかった頁 (= `kept`) は、1 頁 1 行で `.deck/reviews.jsonl` に残す (= `history.py`)。直す前の版 (= 道具が
最後に焼いた版) は取り込みの最後に手直し版で上書きされるので、手直し版の控えの隣に `-built` を付けて写す。

⚠ **書く前に焼き直して、手直し版と全頁の文言と絵が一致することを確かめる。**1 か所でも
違えば 1 file も書かずに止める (= 取り込んだつもりで直しが消える、を作らない)。
"""

from __future__ import annotations

import difflib
import os
import shutil
import tempfile
import tomllib
import zipfile
from dataclasses import dataclass, field
from dataclasses import replace as with_
from datetime import datetime
from pathlib import Path

from lxml import etree

from ..._common.page_label import page_label
from ..._common.slide import first_slide_number, read
from ..._common.archive import Archive
from ..._common.xml_part import load_part_text
from ...deck.build import build
from ...deck.pages.swap import NS, pictures
from ...project.files.manifest import Manifest, ManifestError
from ...project.files.recipes import dump, page_block_end, toml_key
from .drawn import CHART_NS, DrawnShape, chart_part, plain, read_shapes
from .fold import keep_safe
from .placed import place_edit, set_once
from ..diff.compare import page_changes
from ..history import record
from ..ledger import last_machine_build, remember, touched_by_hand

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
class _Placed:
    """A page written back into the cells that drew it, with what is needed to take it back when it does not bake as edited."""

    #: 新しい manifest の何頁目か (= 0 始まり) と、手直し版の何頁目か (= 0 始まり)
    at: int
    edited: int
    #: 頁の記録の行 (= 焼き直して合わなければ `edited` に書き直す) と、この頁のために書いた素材
    row: dict
    assets: tuple[Path, ...]


@dataclass(frozen=True)
class _Page:
    texts: tuple[str, ...]
    shape: str
    pictures: tuple[bytes, ...]
    picture_names: tuple[str, ...]
    #: 頁が持つグラフ (`ppt/charts/chartN.xml`) の、系列ごとの名・項目・数と、題 (= グラフの題・軸の題) の文。頁に現れる順
    charts: tuple[tuple, ...] = ()
    #: 頁の図形を、描いた順に (= 名前・位置・文・絵・グラフ。`compose` の頁の直しを宣言のマスへ戻す)
    drawn: tuple[DrawnShape, ...] = ()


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
    placed: list[_Placed] = []
    matcher = difflib.SequenceMatcher(None, [p.texts for p in ours], [p.texts for p in theirs],
                                      autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        pairs = list(zip(range(i1, i2), range(j1, j2)))
        for i, j in pairs:
            new_pages.append(_take(i, j, ours[i], theirs[j], raw_pages[i], manifest,
                                   workspace, shelf, written_assets, result, placed, len(new_pages),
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
    staged = workspace.root / f".{manifest_path.stem}.applying.toml"
    try:
        _keep_what_bakes_as_edited(workspace, staged, text, new_pages, placed, theirs, shelf, manifest.assets,
                                   result, edited_first=edited_first)
        rewritten = _rewrite(text, new_pages)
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
          shelf: str, written: list[Path], result: Applied, placed: list[_Placed], at: int, *,
          reference_first: int, edited_first: int):
    """One page: unchanged, a text or picture change written into its entry, or the edited page.

    `at` は、この頁が新しい manifest の何頁目になるか (= 0 始まり)。宣言のマスへ戻した頁は `placed` に足す。
    """
    entry = manifest.entries[i]
    page = page_label(i + 1, reference_first)
    if (old.texts == new.texts and old.shape == new.shape and old.pictures == new.pictures
            and old.charts == new.charts):
        result.rows.append(_row("kept", old, new, i, j, reference_first, edited_first))
        return i
    row = _row("", old, new, i, j, reference_first, edited_first)
    if raw.get("kind") == "declare" and raw.get("type") == "compose":
        taken = _by_place(i, old, new, raw, manifest, workspace)
        if taken is not None:
            page, how, assets = taken
            written.extend(assets)
            result.notes.append(f"{page_label(i + 1, reference_first)}: {how} changed — written into the cells that drew them")
            row = {**row, "how": how}
            result.rows.append(row)
            placed.append(_Placed(at, j, row, assets))
            return page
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
    return _as_edited(shelf, j + 1, raw)


def _as_edited(shelf: str, page: int, declared: dict) -> dict:
    """The entry that takes the page from the edited deck; the note the page carried stays with it.

    `why` は頁の主役・写す元と、人の直しで分かった好みを持つ。宣言と一緒に捨てると、次の回がそれを読めない。
    """
    return {"kind": "import", "deck": shelf, "page": page, "why": declared.get("why") or "PowerPoint で整えた頁"}


def _by_place(i: int, old: _Page, new: _Page, raw: dict, manifest: Manifest, workspace):
    """A `compose` page with its edits written into the cells whose shapes changed (= its entry, what changed, the assets it wrote); None when they cannot all be.

    絵は取り込む素材の名前と中身を先に決め、書けると決まってから書く (= 書けなければ素材を残さない)。宣言に
    結べない文 (= 頁の題など、マスの外の図形) は、宣言の中に 1 か所だけ在る値として直す。
    """
    folder = workspace.assets / manifest.assets
    pending: list[tuple[Path, bytes]] = []

    def keep(blob: bytes, original: str) -> str:
        name = f"{Path(manifest.out).stem}-p{i + 1}-{len(pending) + 1}{Path(original).suffix.lower()}"
        pending.append((folder / name, blob))
        return name

    taken = place_edit(raw, old.drawn, new.drawn, keep)
    if taken is None or not all(set_once(taken.page, before, after) for before, after in taken.loose):
        return None
    folder.mkdir(parents=True, exist_ok=True)
    for path, blob in pending:
        path.write_bytes(blob)
    return taken.page, taken.how, tuple(path for path, _blob in pending)


def _keep_what_bakes_as_edited(workspace, staged: Path, text: str, pages: list[dict | int], placed: list[_Placed],
                               theirs: list[_Page], shelf: str, assets: str, result: Applied, *,
                               edited_first: int) -> None:
    """Bake the manifest as it would be written, and give the page of each that does not read as it was edited back as the edited page.

    宣言のマスへ戻した頁は、焼き直した頁の図形 (= 色・線・位置・大きさを含む XML) が直した版と同じでなければ、
    宣言では言えなかった直しが残っている。その頁は、人が整えた版を正にする (= `import`)。
    """
    if not placed:
        return
    try:
        staged.write_text(_rewrite(text, pages), encoding="utf-8")
        with tempfile.TemporaryDirectory() as scratch:
            built = _pages(build(workspace, with_(Manifest.load(staged), assets=assets,
                                                  out=str(Path(scratch) / "check.pptx"))))
        unfaithful = [one for one in placed if _read_as(built[one.at], theirs[one.edited]) is not None]
    except ManifestError:
        # 宣言が焼けない時 (= 頁の止める文は `build` が `ManifestError` に包む) は、どの頁が悪いか分からない。戻した頁を全部凍らせる
        unfaithful = list(placed)
    for one in unfaithful:
        pages[one.at] = _as_edited(shelf, one.edited + 1, pages[one.at])
        one.row["how"] = "edited"
        result.notes.append(f"{page_label(one.edited + 1, edited_first)} (edited): the manifest cannot say all of the "
                            "edit (= a colour, a line, or a place it has no word for) — now imported as it was edited")
        for path in one.assets:
            path.unlink(missing_ok=True)


def _read_as(built: _Page, edited: _Page) -> str | None:
    """What of a baked page differs from the edited one (= its words, its shapes, its pictures or its charts), None when nothing."""
    for what in ("texts", "shape", "pictures", "charts"):
        if getattr(built, what) != getattr(edited, what):
            return what
    return None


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
        if kind == "declare" and set_once(raw, before, after):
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


def _pages(deck: Path) -> list[_Page]:
    texts = [tuple(page.texts()) for page in read(deck)]
    order = Archive(deck.parent).order_of(deck)
    out = []
    with zipfile.ZipFile(deck) as archive:
        for number, slide in enumerate(order):
            xml = archive.read(f"ppt/slides/{slide}").decode("utf-8")
            shape = plain(xml)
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
            out.append(_Page(texts[number], shape, tuple(blobs), tuple(names), charts, read_shapes(archive, xml, target)))
    return out


def _chart_parts(archive: zipfile.ZipFile, slide_xml: str, target: dict[str, str]) -> tuple[tuple, ...]:
    """What the charts a slide shows hold that the declaration holds too, one `chart_part` for each, in the order the page shows them."""
    root = load_part_text(slide_xml.encode("utf-8"))
    return tuple(chart_part(archive, chart, target) for chart in root.iterfind(".//c:chart", CHART_NS))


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
