"""Read a deck's outline out of a .pptx: each page's title and kicker, and the sections.

Called by `state.DeckState` whenever a deck is re-read, so the page list can group
pages by chapter. Like `notes.py` it needs only zipfile and the standard XML parser.

A section is PowerPoint's own one (`p14:sectionLst` in `ppt/presentation.xml`), so a
deck sectioned by hand reads the same as one the toolkit built. The title is read the
way the toolkit's `headline()` reads it (the title placeholder, else the largest
declared text); the kicker is the shape whose name starts with `pam:kicker:`.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

from . import notes as notes_mod

_P = notes_mod._P
_A = notes_mod._A
_R = notes_mod._R
_P14 = "{http://schemas.microsoft.com/office/powerpoint/2010/main}"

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
    """What a page list needs from a deck: a title and a kicker per page, and the sections."""

    titles: tuple[str, ...] = ()
    kickers: tuple[str, ...] = ()
    sections: tuple[Section, ...] = ()


def _words(shape: ET.Element) -> str:
    """The words of one shape: its text runs joined by a space, as the toolkit's `headline()` does."""
    return " ".join(t.text for t in shape.iter(f"{_A}t") if t.text).strip()


def _shape_name(shape: ET.Element) -> str:
    props = shape.find(f"{_P}nvSpPr/{_P}cNvPr")
    return props.get("name", "") if props is not None else ""


def _is_title(shape: ET.Element) -> bool:
    ph = shape.find(f"{_P}nvSpPr/{_P}nvPr/{_P}ph")
    return ph is not None and ph.get("type") in _TITLE_TYPES


def _largest_words(shapes: list[ET.Element]) -> str:
    """The shape with the biggest declared run size (first wins a tie); runs that declare no size cannot be measured."""
    best, size = "", 0.0
    for shape in shapes:
        for run in shape.iter(f"{_A}r"):
            words = "".join(t.text or "" for t in run.iter(f"{_A}t")).strip()
            props = run.find(f"{_A}rPr")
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
    for shape in root.iter(f"{_P}sp"):
        if _shape_name(shape).startswith(_KICKER_NAME_PREFIX):
            kicker = kicker or _words(shape)
        else:
            others.append(shape)
    title = next((_words(s) for s in others if _is_title(s) and _words(s)), None)
    return (title if title is not None else _largest_words(others)), kicker


def _slide_parts(zf: zipfile.ZipFile, presentation: ET.Element) -> list[tuple[str, str | None]]:
    """(slide id, slide part path) in page order; the path is None when the slide's relationship is missing."""
    rels = notes_mod._rels(zf, "ppt/presentation.xml")
    parts: list[tuple[str, str | None]] = []
    for entry in presentation.iter(f"{_P}sldId"):
        target = rels.get(entry.get(f"{_R}id") or "")
        is_slide = target is not None and target[0] == notes_mod._SLIDE_TYPE
        parts.append((entry.get("id", ""), target[1] if is_slide else None))
    return parts


def _sections(presentation: ET.Element, position_of: dict[str, int]) -> tuple[Section, ...]:
    """The sections that hold at least one page; ids that name no page are skipped."""
    found: list[Section] = []
    for section in presentation.iter(f"{_P14}section"):
        positions = [position_of[entry.get("id", "")]
                     for entry in section.iter(f"{_P14}sldId")
                     if entry.get("id", "") in position_of]
        if positions:
            found.append(Section(section.get("name", ""), min(positions), len(positions)))
    return tuple(found)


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
            return Outline(tuple(titles), tuple(kickers), _sections(presentation, position_of))
    except (OSError, zipfile.BadZipFile):
        return Outline()
