"""Bake every manifest of the corpus and keep its slide XML, to tell a refactor from a change.

作り直し (= file を動かす、関数を割る) は「動きを変えない」と言って入れるが、test が緑でも
頁が 1 EMU 動いていることがある ― test は書いた人が思いついた所しか見ていない。ここは見本
(= `tests/corpus/`) を焼き、頁の XML をそのまま残す。作り直しの前後で 1 バイトでも違えば、
それは作り直しではなく変更。

    snapshot.py            焼いて、残してある XML (= tests/corpus/snapshot/) を書き直す
    snapshot.py --check    焼いて、残してある XML と比べる (= 違えば終了コード 1)
    snapshot.py --check --same-but-names
                           図形の名前 (= `cNvPr` の `name`) だけ落として比べる。**並び順は落とさない**

頁の XML のほかに、資料が節 (= PowerPoint の `p14:sectionLst`) を持てば、その節を `sections.xml` に、目次の木
(= `customXml` の中の、根が `pam:outline` の部品) を持てば、その部品を `outline.xml` に残す。
節も木も持たない資料 (= 目次の無い見本) には両方とも無いので、足す前と写しが 1 byte も違わない。

⚠ **道具の中身を import しない。**通るのは利用者と同じ入口 (= `init` と `build`) だけ。
中の module を直に呼ぶと、その module を動かす作り直しのたびにここも直すことになり、
比べる側と比べられる側が一緒に動く。

⚠ **案件は repo の外に建てる** (= 中の案件は道具が拒む)。見本は一時の置き場へ写してから焼く。
"""

from __future__ import annotations

import argparse
import contextlib
import filecmp
import hashlib
import io
import re
import shutil
import sys
import tempfile
import time
import tomllib
import xml.etree.ElementTree as ET
import zipfile
from copy import deepcopy
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from pptx_agent_maker.__main__ import main as toolkit  # noqa: E402

CORPUS = REPO / "tests" / "corpus"
KEPT = CORPUS / "snapshot"

#: 違いを見せるときの 1 行の長さ (= 図形 1 つの XML は長いので、頭だけ出す)
SHOWN = 160

_ORDER = re.compile(r'<p:sldId[^>]*r:id="(rId\d+)"')
_SLIDE = re.compile(r'Id="(rId\d+)"[^>]*Target="slides/(slide\d+\.xml)"')
_MEDIA = re.compile(r'Target="\.\./media/([^"]+)"')
#: 節の一覧を持つ `p:ext` (= `p:extLst` の中。ほかの `p:ext` は残さない)
_SECTIONS = re.compile(r'<p:ext uri="\{521415D9-36F7-43E2-AB2F-B90AF26B5E84\}">.*?</p:ext>', re.S)


#: 目次の木の部品の根 (= `customXml/item{N}.xml` の中で、これで始まる物が木)
_OUTLINE_ROOT = re.compile(rb"<pam:outline[ >]")


class SnapshotError(RuntimeError):
    """The corpus could not be baked."""


def bake(corpus: Path, out: Path) -> list[Path]:
    """Build every manifest of `corpus` in a project of its own and write each page's XML under `out`.

    頁は読む順に `page-NN.xml` (+ その頁が指す物と絵の digest の `page-NN.rels`)、グラフは `chartN.xml`。

    見た目を資料全体で決める鍵 (= `[theme]` の `card_look` など) は、案件に 1 つしか書けない。別の見た目で
    焼く資料は `<corpus>/decks/<名前>/` に自分の `workspace.toml` と `manifests/` を持ち (= 絵と recipe は
    corpus のものを使う)、頁は `<out>/<名前>/<manifest>/` に残る。
    """
    manifests = sorted((corpus / "manifests").glob("*.toml"))
    if not manifests:
        raise SnapshotError(f"no manifests under {corpus / 'manifests'}")
    written = _bake_project(corpus, corpus / "workspace.toml", manifests, out)
    for deck in sorted((corpus / "decks").glob("*/workspace.toml")) if (corpus / "decks").is_dir() else []:
        found = sorted((deck.parent / "manifests").glob("*.toml"))
        if not found:
            raise SnapshotError(f"no manifests under {deck.parent / 'manifests'}")
        # 資料の名前は頁の folder の名前になる (= 本線の manifest と同じ名前だと、頁が同じ folder に混ざる)
        if deck.parent.name in {manifest.stem for manifest in manifests}:
            raise SnapshotError(f"the deck {deck.parent.name!r} has the name of a manifest of the corpus — rename one")
        written += _bake_project(corpus, deck, found, out / deck.parent.name)
    return written


def _bake_project(corpus: Path, workspace: Path, manifests: list[Path], out: Path) -> list[Path]:
    """One project: the corpus's pictures and recipes, the `workspace` given, and these manifests built in it."""
    written: list[Path] = []
    with tempfile.TemporaryDirectory() as scratch:
        project = Path(scratch) / "project"
        _run("init", str(project))
        if workspace.is_file():
            shutil.copy2(workspace, project / "workspace.toml")
        if (corpus / "recipes.toml").is_file():
            shutil.copy2(corpus / "recipes.toml", project / "recipes.toml")
        for manifest in manifests:
            shutil.copy2(manifest, project / manifest.name)
        if (corpus / "assets").is_dir():
            shutil.copytree(corpus / "assets", project / "assets", dirs_exist_ok=True)
        # 名前の順に焼く (= 前の manifest が焼いた deck から、後の manifest が頁を輸入できる)
        for manifest in manifests:
            _run("build", str(project), manifest.stem)
            with manifest.open("rb") as handle:
                deck = project / str(tomllib.load(handle)["out"])
            written += _pages(deck, out / manifest.stem)
    return written


def _run(*argv: str) -> str:
    """One of the toolkit's commands, as a person would run it; what it said, or why it stopped."""
    said, complained = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(complained):
        code = toolkit(list(argv))
    if code:
        raise SnapshotError(f"`{' '.join(argv[:1] + argv[-1:])}` stopped with {code}:\n"
                            f"{said.getvalue()}{complained.getvalue()}")
    return said.getvalue()


def _pages(deck: Path, out: Path) -> list[Path]:
    """Each page of a built deck, in reading order, one element to a line, and its sections and outline when it has any."""
    out.mkdir(parents=True, exist_ok=True)
    written = []
    with zipfile.ZipFile(deck) as archive:
        file_of = dict(_SLIDE.findall(archive.read("ppt/_rels/presentation.xml.rels").decode("utf-8")))
        presentation = archive.read("ppt/presentation.xml").decode("utf-8")
        order = [file_of[rid] for rid in _ORDER.findall(presentation) if rid in file_of]
        sections = _SECTIONS.search(presentation)
        if sections:
            written.append(_keep(out / "sections.xml", sections.group(0).encode("utf-8")))
        for name in sorted(archive.namelist()):
            if re.fullmatch(r"customXml/item\d+\.xml", name) and _OUTLINE_ROOT.search(archive.read(name)):
                written.append(_keep(out / "outline.xml", archive.read(name)))
        for number, slide in enumerate(order, start=1):
            written.append(_keep(out / f"page-{number:02d}.xml", archive.read(f"ppt/slides/{slide}")))
            rels = f"ppt/slides/_rels/{slide}.rels"
            if rels in archive.namelist():
                written.append(_keep(out / f"page-{number:02d}.rels", _with_digests(archive, rels)))
        for name in sorted(archive.namelist()):
            if re.fullmatch(r"ppt/charts/chart\d+\.xml", name):
                written.append(_keep(out / Path(name).name, archive.read(name)))
    return written


def _with_digests(archive: zipfile.ZipFile, rels: str) -> bytes:
    """A page's relationships, each picture followed by a digest of the file it names.

    ⚠ **絵は名前でしか指されていない** (= `../media/image1.png`)。同じ形の絵を取り違えても、頁の
    XML も指す名前も変わらない ― 中身の digest を並べて、初めて「同じ絵」と言える。
    """
    xml = archive.read(rels).decode("utf-8")
    for target in sorted(set(_MEDIA.findall(xml))):
        digest = hashlib.sha256(archive.read(f"ppt/media/{target}")).hexdigest()
        xml += f"<!-- {target} sha256 {digest} -->"
    return xml.encode("utf-8")


def _keep(path: Path, xml: bytes) -> Path:
    # pptx の XML は 1 行に全部入っている。要素ごとに折ると、違いが「どの図形か」で読める
    path.write_text(xml.decode("utf-8").replace("><", ">\n<").replace("--><!--", "-->\n<!--") + "\n",
                    encoding="utf-8")
    return path


#: 頁の XML の名前空間 (= 図形の木 `p:spTree` と、図形の位置 `a:off`・`a:ext`、絵や表の指し `r:`)
_NAMESPACES = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
               "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
               "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
#: 頁の図形の木に並ぶ物 (= 1 つ 1 つが上下の順を持つ)
_SHAPE_TAGS = frozenset({"sp", "pic", "graphicFrame", "cxnSp", "grpSp"})
_REL = re.compile(r"<Relationship\b[^>]*>")
_REL_ATTRIBUTE = re.compile(r'(\w+)="([^"]*)"')
_PAGE_FILE = re.compile(r"page-\d+\.xml")
#: 図形の名前の属性 (= `p:cNvPr` の `name`。名前を足す・直す変更が、頁のほかの所を動かさないことを確かめる時に落とす)
_SHAPE_NAME = re.compile(r'(<p:cNvPr\b[^>]*?)\s+name="[^"]*"')

Box = tuple[int, int, int, int]


def _targets(rels: str) -> dict[str, str]:
    """What each relationship id of a page points at (= the file, and the digest of a picture that follows it)."""
    found = {}
    for tag in _REL.findall(rels):
        attributes = dict(_REL_ATTRIBUTE.findall(tag))
        if "Id" in attributes:
            found[attributes["Id"]] = attributes.get("Target", "")
    return found


def _box(shape: ET.Element) -> Box | None:
    """Where a shape stands (= left, top, right, bottom), None for one that has no place of its own (= a placeholder)."""
    offset, extent = shape.find(".//a:off", _NAMESPACES), shape.find(".//a:ext", _NAMESPACES)
    if offset is None or extent is None:
        return None
    left, top = int(offset.get("x", 0)), int(offset.get("y", 0))
    return left, top, left + int(extent.get("cx", 0)), top + int(extent.get("cy", 0))


def _canonical(shape: ET.Element, targets: dict[str, str]) -> str:
    """A shape as it is drawn: without its number and name, and with the files it points at in place of relationship ids."""
    copy = deepcopy(shape)
    for element in copy.iter():
        if element.tag == f"{{{_NAMESPACES['p']}}}cNvPr":
            element.attrib.pop("id", None)
            element.attrib.pop("name", None)
        for key, value in element.attrib.items():
            if key.startswith(f"{{{_NAMESPACES['r']}}}") and value in targets:
                element.set(key, targets[value])
    return ET.tostring(copy, encoding="unicode")


def _is_shape(element: ET.Element) -> bool:
    """Whether an element of the shape tree is a shape (= not the tree's own properties)."""
    return isinstance(element.tag, str) and element.tag.rpartition("}")[2] in _SHAPE_TAGS


def _split_page(xml: str, rels: str) -> tuple[str, list[tuple[str, Box | None]]]:
    """A page as (everything but its shapes, its shapes from the bottom up, each as drawn and where it stands)."""
    root = ET.fromstring(xml)
    tree = root.find("p:cSld/p:spTree", _NAMESPACES)
    if tree is None:
        return ET.tostring(root, encoding="unicode"), []
    targets = _targets(rels)
    shapes = [(_canonical(child, targets), _box(child)) for child in tree if _is_shape(child)]
    for child in [child for child in tree if _is_shape(child)]:
        tree.remove(child)
    return ET.tostring(root, encoding="unicode"), shapes


def _span_meets(first: tuple[int, int], second: tuple[int, int]) -> bool:
    """Whether two stretches share some length (= or touch, when one of them has none: a line)."""
    low, high = max(first[0], second[0]), min(first[1], second[1])
    return low < high or (low == high and (first[0] == first[1] or second[0] == second[1]))


def _overlap(first: Box | None, second: Box | None) -> bool:
    """Whether two shapes may lie one over the other (= a shape with no place of its own may lie over any)."""
    if first is None or second is None:
        return True
    return _span_meets((first[0], first[2]), (second[0], second[2])) and _span_meets((first[1], first[3]), (second[1], second[3]))


def without_names(xml: str) -> str:
    """The page with the `name` of every shape taken off (= everything else, the order of the shapes too, is as it was)."""
    return _SHAPE_NAME.sub(r"\1", xml)


def same_shapes(kept_xml: str, baked_xml: str, kept_rels: str = "", baked_rels: str = "") -> bool:
    """Whether two baked pages draw the same shapes: the same ones, in the same up-and-down order where they lie over each other.

    図形の番号と名前は比べない (= 並びで決まる)。並び順は、重ならない図形どうしなら無視する (= 見た目に効かない)。
    重なる 2 つの上下が入れ替われば、同じと言わない (= 下の図形が上の図形に隠れる)。絵を指す id は、指す先の file で読む。
    """
    kept_rest, kept_shapes = _split_page(kept_xml, kept_rels)
    baked_rest, baked_shapes = _split_page(baked_xml, baked_rels)
    if kept_rest != baked_rest or sorted(shape for shape, _box in kept_shapes) != sorted(shape for shape, _box in baked_shapes):
        return False
    # 同じ図形が複数あれば、現れた順に対応づける (= 同じ物どうしの入れ替えは見分けられず、見た目も同じ)
    places: dict[str, list[int]] = {}
    for position, (shape, _box) in enumerate(baked_shapes):
        places.setdefault(shape, []).append(position)
    taken: dict[str, int] = {}
    moved = []
    for shape, _box in kept_shapes:
        index = taken.get(shape, 0)
        taken[shape] = index + 1
        moved.append(places[shape][index])
    return all(moved[first] < moved[second]
               for first in range(len(kept_shapes)) for second in range(first + 1, len(kept_shapes))
               if _overlap(kept_shapes[first][1], kept_shapes[second][1]))


def _same_relationships(kept: str, baked: str) -> bool:
    """Whether two lists of relationships point at the same files (= the ids may be numbered in another order)."""
    def pointed(rels: str) -> list[str]:
        return sorted(f"{attributes.get('Type')} {attributes.get('Target')}"
                      for attributes in (dict(_REL_ATTRIBUTE.findall(tag)) for tag in _REL.findall(rels)))
    digests = lambda rels: sorted(re.findall(r"<!-- .*? -->", rels))
    return pointed(kept) == pointed(baked) and digests(kept) == digests(baked)


def differences(kept: Path, baked: Path, *, ignoring_order: bool = False, ignoring_names: bool = False,
                tolerated: list[str] | None = None) -> list[str]:
    """What separates two snapshots: a line per file that changed, went missing, or is new.

    `ignoring_order` は、頁 (`page-NN.xml` とその `.rels`) を `same_shapes` で比べる (= 並び順だけの違いは違いに数えない)。
    `ignoring_names` は、頁の図形の名前だけを落として比べる (= 並び順は落とさない。名前を足す変更が、名前のほかを動かして
    いないことを見る)。どちらも、そう数えた頁の名前は `tolerated` へ入れる。
    """
    def files(root: Path) -> set[str]:
        return {str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()}

    old, new = files(kept) if kept.is_dir() else set(), files(baked)
    found = [f"missing  {name}  (= kept, but the corpus no longer bakes it)" for name in sorted(old - new)]
    found += [f"new      {name}  (= baked, but not kept yet)" for name in sorted(new - old)]
    for name in sorted(old & new):
        if filecmp.cmp(kept / name, baked / name, shallow=False):
            continue
        if ignoring_order and _only_in_another_order(kept, baked, name):
            if tolerated is not None and _PAGE_FILE.fullmatch(Path(name).name):
                tolerated.append(name)
            continue
        if ignoring_names and _only_in_names(kept, baked, name):
            if tolerated is not None:
                tolerated.append(name)
            continue
        before = (kept / name).read_text(encoding="utf-8").splitlines()
        after = (baked / name).read_text(encoding="utf-8").splitlines()
        line = next((index for index, (a, b) in enumerate(zip(before, after)) if a != b),
                    min(len(before), len(after)))
        was = before[line][:SHOWN] if line < len(before) else "(the file ends here)"
        now = after[line][:SHOWN] if line < len(after) else "(the file ends here)"
        found.append(f"changed  {name}  line {line + 1}\n    - {was}\n    + {now}")
    return found


def _only_in_another_order(kept: Path, baked: Path, name: str) -> bool:
    """Whether a page of the two snapshots (or the relationships of one) differ only in the order its shapes are drawn in."""
    path = Path(name)
    if path.suffix == ".rels" and (kept / name.replace(".rels", ".xml")).is_file():
        return _same_relationships((kept / name).read_text(encoding="utf-8"), (baked / name).read_text(encoding="utf-8"))
    if not _PAGE_FILE.fullmatch(path.name):
        return False
    rels = name.replace(".xml", ".rels")
    read = lambda root, file: (root / file).read_text(encoding="utf-8") if (root / file).is_file() else ""
    return same_shapes(read(kept, name), read(baked, name), read(kept, rels), read(baked, rels))


def _only_in_names(kept: Path, baked: Path, name: str) -> bool:
    """Whether a page of the two snapshots differs in the names of its shapes alone (= any other file is a difference)."""
    if not _PAGE_FILE.fullmatch(Path(name).name):
        return False
    return (without_names((kept / name).read_text(encoding="utf-8"))
            == without_names((baked / name).read_text(encoding="utf-8")))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="compare with the kept snapshot instead of rewriting it")
    parser.add_argument("--same-shapes", action="store_true",
                        help="with --check: a page that draws the same shapes in another order (= where they do not "
                             "lie over each other) is not a difference")
    parser.add_argument("--same-but-names", action="store_true",
                        help="with --check: a page whose shapes differ in their names alone (= the order of the shapes "
                             "is compared, as it is without this flag) is not a difference")
    parser.add_argument("--corpus", type=Path, default=CORPUS, help="the corpus to bake")
    parser.add_argument("--kept", type=Path, default=None,
                        help="where the snapshot is kept (default: <corpus>/snapshot)")
    args = parser.parse_args(argv)
    if (args.same_shapes or args.same_but_names) and not args.check:
        parser.error("--same-shapes and --same-but-names compare with the kept snapshot: write it with --check")
    if args.same_shapes and args.same_but_names:
        parser.error("--same-shapes and --same-but-names are two ways to compare: give one")
    kept = args.kept or args.corpus / "snapshot"

    started = time.monotonic()
    with tempfile.TemporaryDirectory() as scratch:
        baked = Path(scratch) / "snapshot"
        try:
            written = bake(args.corpus, baked)
        except SnapshotError as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        took = f"{time.monotonic() - started:.1f}s"
        if args.check:
            tolerated: list[str] = []
            found = differences(kept, baked, ignoring_order=args.same_shapes, ignoring_names=args.same_but_names,
                                tolerated=tolerated)
            for line in found:
                print(line)
            if args.same_shapes:
                print(f"snapshot: {len(tolerated)} pages draw the same shapes in another order")
            if args.same_but_names:
                print(f"snapshot: {len(tolerated)} files differ in the names of their shapes alone")
            print(f"snapshot: {len(written)} files baked, {len(found)} differ from {kept} ({took})")
            return 1 if found else 0
        if kept.exists():
            shutil.rmtree(kept)
        shutil.copytree(baked, kept)
    size = sum(path.stat().st_size for path in kept.rglob("*") if path.is_file())
    print(f"snapshot: kept {len(written)} files ({size} bytes) at {kept} ({took})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
