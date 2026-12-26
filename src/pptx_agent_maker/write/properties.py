"""Writing the parts of a deck that no page shows: its properties, and what rode along with the specimen.

`deck.build` calls `write_properties` once, after the sections; `lift` calls it on the template it is about to write.

組んだ資料は見本の package を引き継ぐので、画面に出ない部品には、見本が前に別の資料だった時の中身がそのまま残る
(= 頁の題の一覧・作成者・表紙の縮小画・コメントの作成者)。別の相手へ渡す資料に入らないように、ここで 1 回で
書き直す。

- `app.xml` は、いまの頁から作り直す (= 枚数・隠した頁の数・頁の題)。会社名や管理者は書かない
- `core.xml` は、1 頁目の題だけを持つ。日時も書かないので、同じ資料からは同じ中身になる
- 縮小画・独自のプロパティ・コメントとその作成者・タグ・共同編集の履歴・`customXml` は、指す関係と頁の中の参照を
  外す。目次の木 (= `sections.OUTLINE_NS`) は残す
- 最後に、どの関係からも辿れない部品を消す (= 落とした見本の頁だけが指していた物も、ここで消える)

⚠ **機密ラベルは残す** (= `docMetadata/LabelInfo.xml` と、独自のプロパティの `MSIP_Label_` で始まる行)。資料を守る
ための会社の印で、道具が外すと守りが下がる。

⚠ **レイアウトとマスターのタグは残す。**作図のアドインは、テンプレートの図形の中身をそこに持つ。
"""

from __future__ import annotations

import posixpath
from collections.abc import Iterator, Sequence
from pathlib import Path
from urllib.parse import unquote

from lxml import etree

from .._common.archive import CONTENT_TYPES, edit_part, part_bytes, read_package, write_package
from .._common.slide import BuiltSlide, read
from .._common.xml_part import load_part_text
from .sections import OUTLINE_NS

ROOT_RELS = "_rels/.rels"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
APP_NS = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
VT_NS = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
CORE_NS = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
DC_NS = "http://purl.org/dc/elements/1.1/"
#: 関係の種類の末尾。どの部品が持っていても外す (= コメント・その作成者・共同編集の履歴。どれも人の名前を持つ)
PERSONAL = ("comments", "commentAuthors", "authors", "changesInfo", "revisionInfo")
#: タグを外す部品の置き場 (= レイアウトとマスターは外さない)
UNTAGGED = ("ppt/presentation.xml", "ppt/slides/", "ppt/notesSlides/")
#: 部品の中で、外した関係を指している要素の名前
REFERENCES = ("tags", "custData", "commentRel")
#: 中身が空になったら一緒に消す入れ物の名前 (= 空のまま残すと PowerPoint が修復を求める)
HOLDERS = ("custDataLst", "ext", "extLst")
#: 機密ラベルの行の、名前の頭
LABEL_PREFIX = "MSIP_Label_"
#: 頁の題の組の見出し (= PowerPoint が英語の版で書く語)
TITLES_HEADING = "Slide Titles"


def write_properties(path: Path | str) -> None:
    """Rewrite the properties of the deck at `path` from its pages, and take away what no page shows."""
    path = Path(path)
    pages = read(path)
    infos, parts = read_package(path)
    for rels in [name for name in parts if name.endswith(".rels")]:
        _unlink(parts, rels)
    titles = [page.headline() for page in pages]
    for kind, target in _related(parts, ROOT_RELS):
        if kind == "extended-properties":
            parts[target] = _app(titles, _hidden(parts, pages))
        elif kind == "core-properties":
            parts[target] = _core(titles[0] if titles else "")
        elif kind == "custom-properties":
            _keep_labels(parts, target)
    _drop_unreachable(parts)
    write_package(path, ((infos[name], data) for name, data in parts.items()))


def _owner(rels: str) -> str:
    """The part whose relationships `rels` lists (= "" for the package's own)."""
    folder, name = posixpath.split(rels)
    return posixpath.join(posixpath.dirname(folder), name.removesuffix(".rels"))


def _resolve(owner: str, target: str) -> str:
    """The part name a relationship of `owner` points at."""
    target = unquote(target)
    if target.startswith("/"):
        return target.lstrip("/")
    return posixpath.normpath(posixpath.join(posixpath.dirname(owner), target))


def _related(parts: dict[str, bytes], rels: str) -> Iterator[tuple[str, str]]:
    """Each part inside the package that `rels` points at, with the last word of the relationship's type."""
    if rels not in parts:
        return
    names = {name.lower(): name for name in parts}
    for relationship in load_part_text(parts[rels]):
        if relationship.get("TargetMode") == "External":
            continue
        name = names.get(_resolve(_owner(rels), relationship.get("Target", "")).lower())
        if name is not None:
            yield relationship.get("Type", "").rsplit("/", 1)[-1], name


def _unwanted(parts: dict[str, bytes], owner: str, relationship: etree._Element) -> bool:
    """Whether a relationship of `owner` leads to something a deck handed to someone else must not carry."""
    kind = relationship.get("Type", "").rsplit("/", 1)[-1]
    if kind in PERSONAL:
        return True
    if kind == "tags":
        return owner.startswith(UNTAGGED)
    if kind == "customXml":
        # 手書き (= ink) の部品も同じ種類の関係で指されるので、外すのは `customXml/` の下の部品だけ
        target = _resolve(owner, relationship.get("Target", ""))
        return target.startswith("customXml/") and not _is_outline(parts.get(target))
    return kind == "thumbnail"


def _is_outline(data: bytes | None) -> bool:
    """Whether a custom XML part is the outline the toolkit writes (= told by the namespace of its root)."""
    if data is None:
        return False
    try:
        return load_part_text(data).tag == f"{{{OUTLINE_NS}}}outline"
    except etree.XMLSyntaxError:
        return False


def _unlink(parts: dict[str, bytes], rels: str) -> None:
    """Take the unwanted relationships out of `rels`, and what points at them out of the part that owns it."""
    owner = _owner(rels)
    root = load_part_text(parts[rels])
    gone = [relationship for relationship in root if _unwanted(parts, owner, relationship)]
    if not gone:
        return
    for relationship in gone:
        root.remove(relationship)
    parts[rels] = part_bytes(root)
    if owner in parts:
        _forget(parts, owner, {relationship.get("Id") for relationship in gone})


def _forget(parts: dict[str, bytes], name: str, ids: set[str]) -> None:
    """Remove the elements of the part `name` that name one of the relationships `ids`."""
    root = load_part_text(parts[name])
    found = [node for node in root.iter(etree.Element)
             if node.get(f"{{{R_NS}}}id") in ids and etree.QName(node).localname in REFERENCES]
    if not found:
        return
    for node in found:
        holder = node.getparent()
        holder.remove(node)
        while len(holder) == 0 and etree.QName(holder).localname in HOLDERS:
            holder, emptied = holder.getparent(), holder
            holder.remove(emptied)
    parts[name] = part_bytes(root)


def _hidden(parts: dict[str, bytes], pages: Sequence[BuiltSlide]) -> int:
    """How many of the pages are hidden from the slide show."""
    return sum(load_part_text(parts[f"ppt/slides/{page.name}"]).get("show") in ("0", "false") for page in pages)


def _app(titles: Sequence[str], hidden: int) -> bytes:
    """`app.xml` saying what the pages are, and nothing about who made them or where."""
    root = etree.Element(f"{{{APP_NS}}}Properties", nsmap={None: APP_NS, "vt": VT_NS})
    etree.SubElement(root, f"{{{APP_NS}}}Slides").text = str(len(titles))
    etree.SubElement(root, f"{{{APP_NS}}}HiddenSlides").text = str(hidden)
    pairs = etree.SubElement(etree.SubElement(root, f"{{{APP_NS}}}HeadingPairs"),
                             f"{{{VT_NS}}}vector", size="2", baseType="variant")
    etree.SubElement(etree.SubElement(pairs, f"{{{VT_NS}}}variant"), f"{{{VT_NS}}}lpstr").text = TITLES_HEADING
    etree.SubElement(etree.SubElement(pairs, f"{{{VT_NS}}}variant"), f"{{{VT_NS}}}i4").text = str(len(titles))
    listing = etree.SubElement(etree.SubElement(root, f"{{{APP_NS}}}TitlesOfParts"),
                               f"{{{VT_NS}}}vector", size=str(len(titles)), baseType="lpstr")
    for title in titles:
        etree.SubElement(listing, f"{{{VT_NS}}}lpstr").text = title
    return part_bytes(root)


def _core(title: str) -> bytes:
    """`core.xml` holding the title alone."""
    root = etree.Element(f"{{{CORE_NS}}}coreProperties", nsmap={"cp": CORE_NS, "dc": DC_NS})
    etree.SubElement(root, f"{{{DC_NS}}}title").text = title
    return part_bytes(root)


def _keep_labels(parts: dict[str, bytes], name: str) -> None:
    """Keep the rows of the custom properties that are the sensitivity label; with none, take the part's relationship away."""
    root = load_part_text(parts[name])
    labels = [row for row in root if row.get("name", "").startswith(LABEL_PREFIX)]
    if not labels:
        edit_part(parts, ROOT_RELS, _without_custom_properties)
        return
    for row in list(root):
        root.remove(row)
    for number, row in enumerate(labels, start=2):  # pid は 2 から数える決まり
        row.set("pid", str(number))
        root.append(row)
    parts[name] = part_bytes(root)


def _without_custom_properties(rels: etree._Element) -> None:
    """Take the relationship to the custom properties out of the package's own list."""
    for relationship in list(rels):
        if relationship.get("Type", "").endswith("/custom-properties"):
            rels.remove(relationship)


def _drop_unreachable(parts: dict[str, bytes]) -> None:
    """Remove every part no chain of relationships from the package leads to, with its entry in the content types."""
    reached: set[str] = set()
    waiting = [ROOT_RELS]
    while waiting:
        rels = waiting.pop()
        if rels not in parts or rels in reached:
            continue
        reached.add(rels)
        for _kind, name in _related(parts, rels):
            if name not in reached:
                reached.add(name)
                folder, base = posixpath.split(name)
                waiting.append(posixpath.join(folder, "_rels", f"{base}.rels"))
    gone = {name for name in parts if name not in reached and name != CONTENT_TYPES and not name.endswith("/")}
    if not gone:
        return
    for name in gone:
        del parts[name]
    lowered = {f"/{name}".lower() for name in gone}

    def forget(types: etree._Element) -> None:
        for entry in list(types):
            if unquote(entry.get("PartName", "")).lower() in lowered:
                types.remove(entry)

    edit_part(parts, CONTENT_TYPES, forget)
