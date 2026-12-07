"""Circles that overlap in a cell, with what they share in the middle (= `overlap = { sets = [ … ], shared }`)."""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page
from ..bodies import arrange
from ..core.part import Part, Room
from ..core.read import Spec


class Overlap(Part):
    """Overlapping circles that take the whole cell (= what they hold is read as they are drawn)."""

    name = "overlap"

    def read(self, spec: Spec, cell: dict, what: str) -> object:
        return cell["overlap"]

    def draw(self, page: Page, spec: Spec, read: object, rect: Rect, what: str, room: Room) -> Rect | None:
        sets, shared = arrange.overlap_sets(spec, read, f"{what}, overlap")
        arrange.overlap(page, rect, sets, shared, what)
        return None
