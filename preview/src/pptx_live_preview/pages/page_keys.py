"""A key for each page of a deck: two pages with the same key are drawn as the same picture.

The key is a hash of everything that decides the picture of a page: its slide, everything the slide points to (layout,
master, theme, pictures, charts, embedded files), the number it prints, whether it is hidden, what is true of the
whole deck (slide size, default text style, table styles, embedded typefaces) and the settings the pictures are drawn
with. Where something that decides the picture is not in the file (a picture linked from outside, a date field), the
page has no key, and the page is always drawn.

⚠ **The key is a hash of what the pages hold, not of their names**: a deck that is built again names its pictures and
charts in the order it meets them, so a page moved above another is the same page under other names, and the names do
not go into the key. What is left out, and why, is listed beside `NOT_DRAWN` and `NOT_DECK_WIDE`.
"""

from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from pptx_live_preview.pages._package import Package
from pptx_live_preview.render import UNREADABLE, SlideNumbering

_DRAWING = "http://schemas.openxmlformats.org/drawingml/2006/main"
_PRESENTATION = "http://schemas.openxmlformats.org/presentationml/2006/main"
_FIELD = f"{{{_DRAWING}}}fld"
_SHAPE = f"{{{_PRESENTATION}}}sp"
_PLACEHOLDER = f"{{{_PRESENTATION}}}nvSpPr/{{{_PRESENTATION}}}nvPr/{{{_PRESENTATION}}}ph"

#: What a page does not follow when it takes in what it points to: other slides (a link to one is not drawn, and
#: following it would tie every page to the pages it links to), notes and comments (not in the picture of a page),
#: and a link out (the address is not drawn).
NOT_DRAWN = frozenset({"slide", "notesSlide", "notesMaster", "handoutMaster", "hyperlink", "comments", "commentAuthors"})
#: What the deck-wide part leaves out of what `ppt/presentation.xml` points to: the slides, the masters (each page takes
#: in its own), and what the application writes about the file's state and not about the pages (view and
#: presentation properties, the toolkit's own notes in custom XML).
NOT_DECK_WIDE = frozenset({"slide", "slideMaster", "notesMaster", "handoutMaster", "viewProps", "presProps", "customXml"})
#: The field types the slide's picture depends on besides its own words: the date is the day it is drawn on, and the
#: slide number is the place the page stands at.
DATE_FIELDS = "datetime"
NUMBER_FIELD = "slidenum"

_LAYOUT = "slideLayout"
_MASTER = "slideMaster"
_MASTER_TAG = re.compile(rb"<(?:\w+:)?sldMaster\b")
_CHART_TAG = re.compile(rb"<(?:\w+:)?chartSpace\b")
#: What a chart points to for its numbers to be edited in a spreadsheet. ⚠ It is left out of the key: LibreOffice draws a
#: chart from the numbers the chart's own part holds, and a deck that is built again writes the workbook anew every
#: time, with the time in it (= measured: a workbook with other numbers in it draws 30 of 30 pages as they were, a chart
#: with other numbers in its own part draws all 30 differently).
_EDITING_DATA = "package"
#: What `ppt/presentation.xml` holds that is about which slides there are and in which order, and not about how
#: a page is drawn: the list of slides, the sections that list them again, and the custom shows.
_ABOUT_THE_ORDER = (
    re.compile(rb"<p:sldIdLst\b.*?</p:sldIdLst>|<p:sldIdLst\s*/>", re.S),
    re.compile(rb"<p14:sectionLst\b.*?</p14:sectionLst>", re.S),
    re.compile(rb"<p:custShowLst\b.*?</p:custShowLst>", re.S),
)
_NOT_READ = (*UNREADABLE, ET.ParseError, OSError, RecursionError)


def page_keys(prepared: Path, numbering: SlideNumbering, context: str) -> tuple[str | None, ...] | None:
    """The key of each page of `prepared`, in reading order; a page that must always be drawn has None.

    `prepared` is the deck as it is handed to LibreOffice (the page numbers fixed as words where PowerPoint
    numbers differently), `numbering` is what the deck's pages print, read from the deck as it was saved, and `context`
    names the settings a picture is drawn with (the resolutions and the way of drawing). Returns None when the deck
    cannot be read.
    """
    try:
        with Package.open(prepared) as package:
            digests = _Digests(package)
            deck_wide = _deck_wide(package, digests)
            if deck_wide is None:
                return (None,) * len(numbering.parts)
            return tuple(
                None if part is None else _key(package, digests, context, deck_wide, part, number, is_hidden)
                for part, number, is_hidden in zip(numbering.parts, numbering.numbers, numbering.hidden))
    except _NOT_READ:
        return None


def _key(package: Package, digests: _Digests, context: str, deck_wide: str, part: str, number: int,
         is_hidden: bool) -> str | None:
    """The key of one slide, or None when its picture depends on what is not in the file or on the day."""
    try:
        own = digests.of(part)
        if own is None:
            return None
        layout = _pointed_to(package, part, _LAYOUT)
        master = _pointed_to(package, layout, _MASTER) if layout else None
        prints_number = False
        for name, is_own in ((part, True), (layout, False), (master, False)):
            if name is None:
                continue
            tree = ET.fromstring(package.read(name))
            # ⚠ A placeholder on a layout or a master is drawn only on a slide that has the placeholder too (= measured:
            # the date and the number in them are not on a page), so what stands in one is not the picture's; a slide's
            # own placeholder is. A text box on a layout or a master is on every page: it prints the date of the day
            # and the number of the place (= measured).
            kinds = _field_kinds(tree, in_placeholders=is_own)
            if any(kind.startswith(DATE_FIELDS) for kind in kinds):
                return None
            prints_number = prints_number or NUMBER_FIELD in kinds
    except KeyError:
        return None
    return _mixed(context, deck_wide, own, str(number) if prints_number else "", "hidden" if is_hidden else "")


def _deck_wide(package: Package, digests: _Digests) -> str | None:
    """What is true of the whole deck and bears on every page, or None when some of it is not in the file."""
    presentation = package.read("ppt/presentation.xml")
    for about_the_order in _ABOUT_THE_ORDER:
        presentation = about_the_order.sub(b"", presentation)
    parts = []
    for relation in package.relations("ppt/presentation.xml"):
        if relation.kind in NOT_DECK_WIDE:
            continue
        digest = None if relation.target is None else digests.of(relation.target)
        if digest is None:
            return None
        parts.append(digest)
    return _mixed(presentation, *parts)


def _pointed_to(package: Package, part: str | None, kind: str) -> str | None:
    """The part `part` points to by a relationship of `kind`, if it does."""
    if part is None:
        return None
    return next((relation.target for relation in package.relations(part) if relation.kind == kind), None)


def _field_kinds(tree: ET.Element, *, in_placeholders: bool) -> frozenset[str]:
    """The types of the fields in `tree`, leaving out the ones that stand in a placeholder unless `in_placeholders`."""
    if in_placeholders:
        return frozenset(field.get("type", "") for field in tree.iter(_FIELD))
    in_placeholder = {field for shape in tree.iter(_SHAPE) if shape.find(_PLACEHOLDER) is not None
                      for field in shape.iter(_FIELD)}
    return frozenset(field.get("type", "") for field in tree.iter(_FIELD) if field not in in_placeholder)


def _mixed(*items: str | bytes) -> str:
    """One hash of all of `items`, each told from the next by its length."""
    mixed = hashlib.sha256()
    for item in items:
        data = item.encode("utf-8") if isinstance(item, str) else item
        mixed.update(len(data).to_bytes(8, "big"))
        mixed.update(data)
    return mixed.hexdigest()


class _Digests:
    """A hash of each part and of everything it points to, worked out once for each part."""

    def __init__(self, package: Package) -> None:
        self._package = package
        self._done: dict[str, str | None] = {}
        self._open: set[str] = set()

    def of(self, part: str) -> str | None:
        """The hash of `part` and what it points to (relationship by relationship), or None when something that
        decides the picture is outside the file or missing from it."""
        if part in self._done:
            return self._done[part]
        if part in self._open:  # a part that points back to one that is being read
            return _mixed("cycle")
        self._open.add(part)
        try:
            self._done[part] = self._worked_out(part)
        finally:
            self._open.discard(part)
        return self._done[part]

    def _worked_out(self, part: str) -> str | None:
        if not self._package.has(part):
            return None
        data = self._package.read(part)
        # ⚠ A master points to every layout built on it, and a page takes in only its own layout: following the others
        # would tie every page to every layout.
        is_master = _MASTER_TAG.search(data[:4096]) is not None
        is_chart = _CHART_TAG.search(data[:4096]) is not None
        items: list[str | bytes] = [data]
        for relation in sorted(self._package.relations(part), key=lambda found: found.id):
            if relation.kind in NOT_DRAWN or (is_master and relation.kind == _LAYOUT) or (
                    is_chart and relation.kind == _EDITING_DATA):
                continue
            digest = None if relation.target is None else self.of(relation.target)
            if digest is None:
                return None
            items += [relation.id, relation.kind, digest]
        return _mixed(*items)

