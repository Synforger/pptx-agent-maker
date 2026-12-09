"""Read a deck's outline out of a .pptx: each page's title and kicker, the sections and the tree.

Called by `state.DeckState` whenever a deck is re-read, so the page list can show the
deck as a tree of chapters. Like `notes.py` it needs only zipfile and the standard XML parser.

The tree is the toolkit's own `pam:outline` part under `customXml/` (chapters, parts and
pages nested in reading order). A deck without that part gets a one-level tree from
PowerPoint's sections (`p14:sectionLst` in `ppt/presentation.xml`), so a deck sectioned
by hand reads like one the toolkit built, and a deck with neither has an empty tree
(= a flat list). The title is read the way the toolkit's `headline()` reads it (the title
placeholder, else the largest declared text); the kicker is the shape whose name starts
with `pam:kicker:`.
"""

from __future__ import annotations

import re
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

from .notes import A, P, R, SLIDE_TYPE, rels

_P14 = "{http://schemas.microsoft.com/office/powerpoint/2010/main}"
_PAM = "{urn:synforger:pptx-agent-maker:outline:1}"
_CUSTOM_XML_ITEM = re.compile(r"customXml/item\d+\.xml")

#: what a node of the tree can be; a kind the file names otherwise is read as the neutral one
_KINDS = ("chapter", "part", "group")
_NEUTRAL_KIND = "group"
_SECTION_KIND = "chapter"

_TITLE_TYPES = ("title", "ctrTitle")
_KICKER_NAME_PREFIX = "pam:kicker:"
#: `sz` is in hundredths of a point
_HUNDREDTHS = 100


@dataclass(frozen=True)
class Section:
    """One chapter of the deck: its name, where it starts (from 0) and how many pages it holds."""

    name: str
    first: int
    count: int


@dataclass(frozen=True)
class Outline:
    """What a page list needs from a deck: a title and a kicker per page, the sections and the tree."""

    titles: tuple[str, ...] = ()
    kickers: tuple[str, ...] = ()
    sections: tuple[Section, ...] = ()
    #: the tree in reading order, ready for JSON: a node is {"name", "kind", "items"}, a page is {"page": position from 0}
    tree: tuple[dict, ...] = ()


def _words(shape: ET.Element) -> str:
    """The words of one shape: its text runs joined by a space, as the toolkit's `headline()` does."""
    return " ".join(t.text for t in shape.iter(f"{A}t") if t.text).strip()


def _shape_name(shape: ET.Element) -> str:
    props = shape.find(f"{P}nvSpPr/{P}cNvPr")
    return props.get("name", "") if props is not None else ""


def _is_title(shape: ET.Element) -> bool:
    ph = shape.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
    return ph is not None and ph.get("type") in _TITLE_TYPES


def _largest_words(shapes: list[ET.Element]) -> str:
    """The shape with the biggest declared run size (first wins a tie); runs that declare no size cannot be measured."""
    best, size = "", 0.0
    for shape in shapes:
        for run in shape.iter(f"{A}r"):
            words = "".join(t.text or "" for t in run.iter(f"{A}t")).strip()
            props = run.find(f"{A}rPr")
            declared = props.get("sz") if props is not None else None
            if words and declared and int(declared) / _HUNDREDTHS > size:
                best, size = _words(shape), int(declared) / _HUNDREDTHS
    return best


def _title_and_kicker(slide_xml: bytes) -> tuple[str, str]:
    """The title and the kicker of one slide's XML; an empty string where the page has none."""
    try:
        root = ET.fromstring(slide_xml)
    except ET.ParseError:
        return "", ""
    kicker = ""
    others: list[ET.Element] = []
    for shape in root.iter(f"{P}sp"):
        if _shape_name(shape).startswith(_KICKER_NAME_PREFIX):
            kicker = kicker or _words(shape)
        else:
            others.append(shape)
    title = next((_words(s) for s in others if _is_title(s) and _words(s)), None)
    return (title if title is not None else _largest_words(others)), kicker


def _slide_parts(zf: zipfile.ZipFile, presentation: ET.Element) -> list[tuple[str, str | None]]:
    """(slide id, slide part path) in page order; the path is None when the slide's relationship is missing."""
    package_rels = rels(zf, "ppt/presentation.xml")
    parts: list[tuple[str, str | None]] = []
    for entry in presentation.iter(f"{P}sldId"):
        target = package_rels.get(entry.get(f"{R}id") or "")
        is_slide = target is not None and target[0] == SLIDE_TYPE
        parts.append((entry.get("id", ""), target[1] if is_slide else None))
    return parts


def _section_members(presentation: ET.Element, position_of: dict[str, int]) -> list[tuple[str, list[int]]]:
    """(name, page positions) of each section that holds at least one page; ids that name no page are skipped."""
    found: list[tuple[str, list[int]]] = []
    for section in presentation.iter(f"{_P14}section"):
        positions = [position_of[entry.get("id", "")]
                     for entry in section.iter(f"{_P14}sldId")
                     if entry.get("id", "") in position_of]
        if positions:
            found.append((section.get("name", ""), positions))
    return found


def _sections(members: list[tuple[str, list[int]]]) -> tuple[Section, ...]:
    return tuple(Section(name, min(positions), len(positions)) for name, positions in members)


def _tree_of_sections(members: list[tuple[str, list[int]]], page_count: int) -> tuple[dict, ...]:
    """One chapter per section, in page order; a page outside every section stays a page of the root; no sections, no tree."""
    if not members:
        return ()
    chapter_of = {position: n for n, (_, positions) in enumerate(members) for position in positions}
    items: list[dict] = []
    started: set[int] = set()
    for position in range(page_count):
        n = chapter_of.get(position)
        if n is None:
            items.append({"page": position})
        elif n not in started:
            started.add(n)
            name, positions = members[n]
            items.append({"name": name, "kind": _SECTION_KIND,
                          "items": [{"page": p} for p in sorted(set(positions))]})
    return tuple(items)


def _tree_items(parent: ET.Element, position_of: dict[str, int], seen: set[int]) -> list[dict]:
    """The nodes and pages under one element of the toolkit's outline; ids that name no page, or a page already placed, are skipped."""
    items: list[dict] = []
    for child in parent:
        if child.tag == f"{_PAM}slide":
            position = position_of.get(child.get("id", ""))
            if position is not None and position not in seen:
                seen.add(position)
                items.append({"page": position})
        elif child.tag == f"{_PAM}node":
            inner = _tree_items(child, position_of, seen)
            if inner:
                kind = child.get("kind", "")
                items.append({"name": child.get("name", ""), "kind": kind if kind in _KINDS else _NEUTRAL_KIND,
                              "items": inner})
    return items


def _tree_of_outline_part(zf: zipfile.ZipFile, position_of: dict[str, int]) -> tuple[dict, ...]:
    """The tree of the toolkit's `pam:outline` part, with every page placed once; empty when the deck has no such part."""
    for name in zf.namelist():
        if not _CUSTOM_XML_ITEM.fullmatch(name):
            continue
        try:
            root = ET.fromstring(zf.read(name))
        except ET.ParseError:
            continue
        if root.tag != f"{_PAM}outline":
            continue
        try:
            seen: set[int] = set()
            items = _tree_items(root, position_of, seen)
        except RecursionError:
            continue
        if not items:
            continue
        # a page the tree leaves out still belongs in the list, after the rest
        items.extend({"page": position} for position in range(len(position_of)) if position not in seen)
        return tuple(items)
    return ()


def fitted_tree(tree: Sequence[dict], page_count: int) -> list[dict]:
    """`tree` cut to the `page_count` pages that are drawn, with the drawn pages it lacks added to the root.

    A tree is empty for a flat list, and stays empty. A node left with no page is dropped.
    """
    seen: set[int] = set()

    def cut(items: Sequence[dict]) -> list[dict]:
        kept: list[dict] = []
        for item in items:
            if "page" in item:
                if item["page"] < page_count:
                    seen.add(item["page"])
                    kept.append({"page": item["page"]})
            else:
                inner = cut(item["items"])
                if inner:
                    kept.append({**item, "items": inner})
        return kept

    fitted = cut(tree)
    if fitted:
        fitted.extend({"page": position} for position in range(page_count) if position not in seen)
    return fitted


def read(pptx: Path) -> Outline:
    """The outline of a .pptx, in page order; an empty one when the file cannot be read.

    Never raises: the outline only decorates the page list, so a deck it cannot read
    must not stop the preview.
    """
    try:
        with zipfile.ZipFile(pptx) as zf:
            try:
                presentation = ET.fromstring(zf.read("ppt/presentation.xml"))
            except (KeyError, ET.ParseError):
                return Outline()
            parts = _slide_parts(zf, presentation)
            titles: list[str] = []
            kickers: list[str] = []
            for _, part in parts:
                try:
                    title, kicker = _title_and_kicker(zf.read(part)) if part else ("", "")
                except KeyError:
                    title, kicker = "", ""
                titles.append(title)
                kickers.append(kicker)
            position_of = {slide_id: i for i, (slide_id, _) in enumerate(parts)}
            members = _section_members(presentation, position_of)
            tree = _tree_of_outline_part(zf, position_of) or _tree_of_sections(members, len(parts))
            return Outline(tuple(titles), tuple(kickers), _sections(members), tree)
    except (OSError, zipfile.BadZipFile):
        return Outline()
