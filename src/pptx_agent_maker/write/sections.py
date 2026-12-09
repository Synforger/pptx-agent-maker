"""Writing the sections of a built deck into its `ppt/presentation.xml`, the way PowerPoint writes them.

`deck.build` calls `write_sections` once, after the deck is packed. A section is PowerPoint's own one
(= `p14:sectionLst` in the `p:extLst` of `p:presentation`), so PowerPoint shows it in the slide sorter and a reader
(= the live preview's sidebar) needs nothing but that XML.

⚠ **PowerPoint repairs a file whose `p:presentation` children or `p:ext` are out of order.** `p:extLst` is the last
child of `p:presentation`, and the section list is the first `p:ext` in it (= where PowerPoint puts it). A section
names the slides by their `p:sldId` ids, so the list is written from the deck's own `p:sldIdLst`, never from a number
kept elsewhere.
"""

from __future__ import annotations

import os
import uuid
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from lxml import etree

from .._common.xml_part import load_part_text

if TYPE_CHECKING:
    from ..deck.sections import Section

PRESENTATION = "ppt/presentation.xml"
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
P14_NS = "http://schemas.microsoft.com/office/powerpoint/2010/main"
#: the `uri` of the `p:ext` that holds the section list (= what PowerPoint writes)
SECTION_EXT_URI = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"
#: the section ids are made from this, a name and a position, so a rebuilt deck gets the same ids
SECTION_NAMESPACE = uuid.UUID("0b6e1a52-3f0c-5d2e-9a47-6f1c2b8d4e90")


def write_sections(path: Path | str, sections: Sequence[Section]) -> None:
    """Put `sections` into the deck at `path`, replacing the sections it had (= none given: it ends with none).

    ファイルは、節を足す・外す時だけ書き直す。節が無く、節を持っていなかった資料は 1 byte も変わらない。
    """
    path = Path(path)
    with zipfile.ZipFile(path) as archive:
        root = load_part_text(archive.read(PRESENTATION))
        had_sections = _clear(root)
        if not sections and not had_sections:
            return
        if sections:
            _write(root, sections)
        after = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        parts = [(info, archive.read(info)) for info in archive.infolist()]
    scratch = path.with_name(path.name + ".sections")
    try:
        with zipfile.ZipFile(scratch, "w") as rewritten:
            for info, data in parts:
                rewritten.writestr(info, after if info.filename == PRESENTATION else data)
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


def _write(root: etree._Element, sections: Sequence[Section]) -> None:
    """Add the section list as the first `p:ext` of the (last) `p:extLst`."""
    slide_ids = [slide.get("id") for slide in root.iterfind(f"{{{P_NS}}}sldIdLst/{{{P_NS}}}sldId")]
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
