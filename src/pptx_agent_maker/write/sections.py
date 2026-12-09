"""Writing the sections and the outline of a built deck into it, the way PowerPoint writes them.

`deck.build` calls `write_sections` once, after the deck is packed. A section is PowerPoint's own one
(= `p14:sectionLst` in the `p:extLst` of `p:presentation`), so PowerPoint shows it in the slide sorter and a reader
(= the live preview's sidebar) needs nothing but that XML.

A section has one level, so the outline (= chapter → part → page, `deck.sections.Node`) goes into a `customXml` part
beside it: `customXml/item{N}.xml` rooted at `pam:outline`, with its `itemProps{N}.xml`, the rels that point at it
and the content-type entry, as OPC lays a custom XML part out. A reader finds the part by that root's namespace.

⚠ **PowerPoint repairs a file whose `p:presentation` children or `p:ext` are out of order.** `p:extLst` is the last
child of `p:presentation`, and the section list is the first `p:ext` in it (= where PowerPoint puts it). A section
names the slides by their `p:sldId` ids, so the list is written from the deck's own `p:sldIdLst`, never from a number
kept elsewhere.
"""

from __future__ import annotations

import os
import re
import uuid
import zipfile
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from lxml import etree

from .._common.xml_part import load_part_text

if TYPE_CHECKING:
    from ..deck.sections import Node, Section

PRESENTATION = "ppt/presentation.xml"
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
P14_NS = "http://schemas.microsoft.com/office/powerpoint/2010/main"
#: the `uri` of the `p:ext` that holds the section list (= what PowerPoint writes)
SECTION_EXT_URI = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"
#: the section ids are made from this, a name and a position, so a rebuilt deck gets the same ids
SECTION_NAMESPACE = uuid.UUID("0b6e1a52-3f0c-5d2e-9a47-6f1c2b8d4e90")

OUTLINE_NS = "urn:synforger:pptx-agent-maker:outline:1"
PRESENTATION_RELS = "ppt/_rels/presentation.xml.rels"
CONTENT_TYPES = "[Content_Types].xml"
RELS_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
DATASTORE_NS = "http://schemas.openxmlformats.org/officeDocument/2006/customXml"
CUSTOM_XML_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/customXml"
CUSTOM_XML_PROPS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/customXmlProps"
CUSTOM_XML_PROPS_TYPE = "application/vnd.openxmlformats-officedocument.customXmlProperties+xml"
#: the outline's item id is made from this, the number of the part and the first node's name, so a rebuilt deck gets the same id
OUTLINE_NAMESPACE = uuid.UUID("7d3c9e10-52a4-5b8f-8e61-2c0f4a9b1d73")
_ITEM = re.compile(r"customXml/item(\d+)\.xml")
_RELATIONSHIP_ID = re.compile(r"rId(\d+)")


def write_sections(path: Path | str, sections: Sequence[Section], outline: Sequence[Node] = ()) -> None:
    """Put `sections` and `outline` into the deck at `path`, replacing the ones it had (= none given: it ends with none).

    ファイルは、節か木を足す・外す時だけ、1 回で書き直す。どちらも無く、持っていなかった資料は 1 byte も変わらない。
    """
    path = Path(path)
    with zipfile.ZipFile(path) as archive:
        infos = {info.filename: info for info in archive.infolist()}
        parts = {name: archive.read(info) for name, info in infos.items()}
    root = load_part_text(parts[PRESENTATION])
    had_sections = _clear(root)
    had_outline = _clear_outline(parts)
    if not sections and not outline and not had_sections and not had_outline:
        return
    slide_ids = [slide.get("id") for slide in root.iterfind(f"{{{P_NS}}}sldIdLst/{{{P_NS}}}sldId")]
    if sections:
        _write(root, sections, slide_ids)
    if outline:
        _check_outline(outline, len(slide_ids))
    parts[PRESENTATION] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    if outline:
        _write_outline(parts, outline, slide_ids)
    scratch = path.with_name(path.name + ".sections")
    try:
        with zipfile.ZipFile(scratch, "w") as rewritten:
            for name, data in parts.items():
                rewritten.writestr(infos.get(name) or _new_info(name, infos[PRESENTATION]), data)
        os.replace(scratch, path)
    finally:
        scratch.unlink(missing_ok=True)


def _clear(root: etree._Element) -> bool:
    """Take away the section list the deck came with (= its slide ids are not the ones the deck has now); whether it had one."""
    holder = root.find(f"{{{P_NS}}}extLst")
    if holder is None:
        return False
    found = [ext for ext in holder.findall(f"{{{P_NS}}}ext") if ext.get("uri") == SECTION_EXT_URI]
    for ext in found:
        holder.remove(ext)
    if found and len(holder) == 0:
        root.remove(holder)
    return bool(found)


def _write(root: etree._Element, sections: Sequence[Section], slide_ids: Sequence[str]) -> None:
    """Add the section list as the first `p:ext` of the (last) `p:extLst`."""
    held = sum(section.count for section in sections)
    if held != len(slide_ids) or any(after.first != before.first + before.count
                                     for before, after in zip(sections, sections[1:])) or sections[0].first != 1:
        raise ValueError(f"the sections hold {held} pages in {len(sections)} sections but the deck has "
                         f"{len(slide_ids)} slides — a section list must cover every slide once, in order")
    holder = root.find(f"{{{P_NS}}}extLst")
    if holder is None:
        holder = etree.SubElement(root, f"{{{P_NS}}}extLst")
    ext = etree.Element(f"{{{P_NS}}}ext", uri=SECTION_EXT_URI)
    listing = etree.SubElement(ext, f"{{{P14_NS}}}sectionLst", nsmap={"p14": P14_NS})
    for section in sections:
        guid = uuid.uuid5(SECTION_NAMESPACE, f"{section.first}\n{section.name}")
        node = etree.SubElement(listing, f"{{{P14_NS}}}section", name=section.name, id="{" + str(guid).upper() + "}")
        members = etree.SubElement(node, f"{{{P14_NS}}}sldIdLst")
        for slide_id in slide_ids[section.first - 1:section.first - 1 + section.count]:
            etree.SubElement(members, f"{{{P14_NS}}}sldId", id=slide_id)
    holder.insert(0, ext)


def _new_info(name: str, like: zipfile.ZipInfo) -> zipfile.ZipInfo:
    """The entry of a part the deck did not have: dated as the deck's own parts are, so a rebuilt deck is the same bytes."""
    info = zipfile.ZipInfo(name, date_time=like.date_time)
    info.compress_type = zipfile.ZIP_DEFLATED
    return info


def _outline_items(parts: dict[str, bytes]) -> Iterator[str]:
    """The names of the `customXml` parts that hold an outline (= told by the namespace of the root)."""
    for name, data in parts.items():
        if _ITEM.fullmatch(name):
            try:
                root = load_part_text(data)
            except etree.XMLSyntaxError:
                continue
            if root.tag == f"{{{OUTLINE_NS}}}outline":
                yield name


def _clear_outline(parts: dict[str, bytes]) -> bool:
    """Take away the outline parts the deck came with, with their props, rels and entries; whether it had any."""
    found = list(_outline_items(parts))
    for name in found:
        base = name.rsplit("/", 1)[1]
        del parts[name]
        rels = parts.pop(f"customXml/_rels/{base}.rels", None)
        props = [] if rels is None else [rel.get("Target") for rel in load_part_text(rels)]
        for target in props:
            parts.pop(f"customXml/{target}", None)
            _edit(parts, CONTENT_TYPES, lambda root, target=target: _drop(root, "Override", "PartName", f"/customXml/{target}"))
        _edit(parts, PRESENTATION_RELS, lambda root, base=base: _drop(root, "Relationship", "Target", f"../customXml/{base}"))
    return bool(found)


def _drop(root: etree._Element, tag: str, attribute: str, value: str) -> None:
    """Remove the children `tag` of `root` whose `attribute` is `value`."""
    for node in list(root):
        if etree.QName(node).localname == tag and node.get(attribute) == value:
            root.remove(node)


def _edit(parts: dict[str, bytes], name: str, change: Callable[[etree._Element], None]) -> None:
    """Change a part the deck has as XML, and put it back."""
    root = load_part_text(parts[name])
    change(root)
    parts[name] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _check_outline(outline: Sequence[Node], slide_count: int) -> None:
    """The outline must hold every slide once, in order (= as the sections must)."""
    found = list(_positions(outline))
    if found != list(range(1, slide_count + 1)):
        raise ValueError(f"the outline holds the pages {found} but the deck has {slide_count} slides — an outline "
                         "must hold every slide once, in order")


def _positions(nodes: Sequence[Node | int]) -> Iterator[int]:
    for member in nodes:
        if isinstance(member, int):
            yield member
        else:
            yield from _positions(member.members)


def _write_outline(parts: dict[str, bytes], outline: Sequence[Node], slide_ids: Sequence[str]) -> None:
    """Add the outline as a `customXml` item, with the props, rels and entries OPC asks of one."""
    number = next(n for n in range(1, len(parts) + 2)
                  if f"customXml/item{n}.xml" not in parts and f"customXml/itemProps{n}.xml" not in parts)
    listing = etree.Element(f"{{{OUTLINE_NS}}}outline", nsmap={"pam": OUTLINE_NS})
    _add_nodes(listing, outline, slide_ids)
    parts[f"customXml/item{number}.xml"] = etree.tostring(listing, xml_declaration=True, encoding="UTF-8", standalone=True)

    guid = uuid.uuid5(OUTLINE_NAMESPACE, f"{number}\n{outline[0].name}")
    store = etree.Element(f"{{{DATASTORE_NS}}}datastoreItem", nsmap={"ds": DATASTORE_NS})
    store.set(f"{{{DATASTORE_NS}}}itemID", "{" + str(guid).upper() + "}")
    references = etree.SubElement(store, f"{{{DATASTORE_NS}}}schemaRefs")
    etree.SubElement(references, f"{{{DATASTORE_NS}}}schemaRef").set(f"{{{DATASTORE_NS}}}uri", OUTLINE_NS)
    parts[f"customXml/itemProps{number}.xml"] = etree.tostring(store, xml_declaration=True, encoding="UTF-8", standalone=True)

    own = etree.Element(f"{{{RELS_NS}}}Relationships", nsmap={None: RELS_NS})
    etree.SubElement(own, f"{{{RELS_NS}}}Relationship", Id="rId1", Type=CUSTOM_XML_PROPS_REL, Target=f"itemProps{number}.xml")
    parts[f"customXml/_rels/item{number}.xml.rels"] = etree.tostring(own, xml_declaration=True, encoding="UTF-8", standalone=True)

    _edit(parts, PRESENTATION_RELS, lambda root: _add_relationship(root, number))
    _edit(parts, CONTENT_TYPES, lambda root: _add_content_types(root, number))


def _add_nodes(parent: etree._Element, nodes: Sequence[Node | int], slide_ids: Sequence[str]) -> None:
    for member in nodes:
        if isinstance(member, int):
            etree.SubElement(parent, f"{{{OUTLINE_NS}}}slide", id=slide_ids[member - 1])
        else:
            node = etree.SubElement(parent, f"{{{OUTLINE_NS}}}node", name=member.name, kind=member.kind)
            _add_nodes(node, member.members, slide_ids)


def _add_relationship(root: etree._Element, number: int) -> None:
    taken = [int(found.group(1)) for rel in root if (found := _RELATIONSHIP_ID.fullmatch(rel.get("Id", "")))]
    etree.SubElement(root, f"{{{RELS_NS}}}Relationship", Id=f"rId{max(taken, default=0) + 1}", Type=CUSTOM_XML_REL,
                     Target=f"../customXml/item{number}.xml")


def _add_content_types(root: etree._Element, number: int) -> None:
    if not any(default.get("Extension", "").lower() == "xml" for default in root.findall(f"{{{TYPES_NS}}}Default")):
        root.insert(0, etree.Element(f"{{{TYPES_NS}}}Default", Extension="xml", ContentType="application/xml"))
    etree.SubElement(root, f"{{{TYPES_NS}}}Override", PartName=f"/customXml/itemProps{number}.xml",
                     ContentType=CUSTOM_XML_PROPS_TYPE)
