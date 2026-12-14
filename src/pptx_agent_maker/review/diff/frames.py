"""Where each shape of a page stands and how big it is, before and after: every shape whose place or size changed, and every shape added or removed.

字の差 (`compare`) と同じ頁の対応 (`pages`) で、図形を名前 (= `p:cNvPr` の name) で結ぶ。同じ名前が頁に 2 つ以上あれば、
頁の中の並びで結ぶ。図形の名前と枠の読みは `take/drawn.py` の `read_shapes` を使い、書き直さない。
絵に限らず、図形・表・グラフ・線・組にした図形の枠を全部出す (= 出し過ぎは許し、落とすのは許さない)。
"""

from __future__ import annotations

import re
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from lxml import etree

from ..._common.page_label import page_label
from ..._common.slide import BuiltSlide
from ..._common.xml_part import load_part_text
from ..take.drawn import DrawnShape, read_shapes
from .pages import PagePair, pair_pages

#: 1 pt = 12700 EMU
EMU_PER_POINT = 12700
_TAG = re.compile(r"<p:(\w+)")
_KINDS = {"sp": "shape", "pic": "picture", "cxnSp": "line", "grpSp": "group", "graphicFrame": "frame"}


@dataclass(frozen=True)
class FrameChange:
    """One shape of a page whose frame (= left, top, width, height) is not the same in the two decks, or that only one deck has."""

    page: int
    kind: str
    name: str
    #: 左・上・幅・高さ (EMU)。その版に無い図形と、枠を書かず雛形から継ぐ図形は None
    before: tuple[int, int, int, int] | None
    after: tuple[int, int, int, int] | None
    #: どちらの版にも図形が在るか (= 片方だけに在る図形は足された・消えた)
    in_before: bool = True
    in_after: bool = True

    def render(self, first_number: int = 1) -> str:
        """The change as a line: the page, the kind and name of the shape, and its frame in points before and after."""
        where = f"{page_label(self.page, first_number)}: {self.kind} {self.name}:"
        if not self.in_before:
            return f"{where} + {_frame(self.after)} pt"
        if not self.in_after:
            return f"{where} - {_frame(self.before)} pt"
        return f"{where} {_frame(self.before)} -> {_frame(self.after)} pt"


def frame_changes(built: Path, edited: Path) -> list[FrameChange]:
    """Every shape of a matched page that moved or was resized, was added or was removed (= pages that were added or removed whole are told by `changes`)."""
    found: list[FrameChange] = []
    with zipfile.ZipFile(Path(built)) as old, zipfile.ZipFile(Path(edited)) as new:
        for pair in pair_pages(Path(built), Path(edited)):
            if pair.built is not None and pair.edited is not None:
                found.extend(_pair_changes(pair, old, new))
    return found


def _pair_changes(pair: PagePair, old: zipfile.ZipFile, new: zipfile.ZipFile) -> list[FrameChange]:
    """The frames that differ between two matched pages, the shapes matched by name (= a name that repeats, by its place among them)."""
    before, after = _shapes(old, pair.built), _shapes(new, pair.edited)
    found: list[FrameChange] = []
    for key, (shape, name) in after.items():
        was = before.get(key)
        if was is None:
            found.append(FrameChange(pair.edited.number, _kind_of(shape), name, None, shape.box, in_before=False))
        elif was[0].box != shape.box:
            found.append(FrameChange(pair.edited.number, _kind_of(shape), name, was[0].box, shape.box))
    found.extend(FrameChange(pair.edited.number, _kind_of(shape), name, shape.box, None, in_after=False)
                 for key, (shape, name) in before.items() if key not in after)
    return found


def _shapes(archive: zipfile.ZipFile, page: BuiltSlide) -> dict[tuple[str, int], tuple[DrawnShape, str]]:
    """The shapes of a page by (name, which of that name), each with the name a person reads (= `name [2]` when the name repeats on the page)."""
    try:
        relationships = load_part_text(archive.read(f"ppt/slides/_rels/{page.name}.rels"))
    except KeyError:
        relationships = etree.fromstring(b"<Relationships/>")
    target = {r.get("Id"): r.get("Target", "") for r in relationships}
    drawn = read_shapes(archive, page.xml, target)
    count, seen = Counter(shape.name for shape in drawn), Counter()
    found: dict[tuple[str, int], tuple[DrawnShape, str]] = {}
    for shape in drawn:
        seen[shape.name] += 1
        found[(shape.name, seen[shape.name])] = (
            shape, shape.name if count[shape.name] == 1 else f"{shape.name} [{seen[shape.name]}]")
    return found


def _kind_of(shape: DrawnShape) -> str:
    """What a person calls the shape: a picture, a table, a chart, a line, a group, a frame or a shape (= from the tag its XML starts with)."""
    tag = _TAG.match(shape.body)
    kind = _KINDS.get(tag.group(1) if tag else "", "shape")
    if kind != "frame":
        return kind
    if shape.chart:
        return "chart"
    return "table" if "<a:tbl" in shape.body else kind


def _frame(box: tuple[int, int, int, int] | None) -> str:
    """A frame as `(left, top widthxheight)` in points to one decimal (= `(from the layout)` for a shape that writes none)."""
    if box is None:
        return "(from the layout)"
    left, top, width, height = (f"{value / EMU_PER_POINT:.1f}" for value in box)
    return f"({left}, {top} {width}x{height})"
