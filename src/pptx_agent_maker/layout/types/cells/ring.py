"""Boxes on a ring in a cell, each led to the next by an arrow (= `ring = [ { heading, body, rows }, … ]`).

箱は字の下に段 (= `rows`) を持てる。中の段は箱の地の上に在る (= 濃い地の箱の中の字は、箱を描く時に止める)。
"""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page
from ..bodies import arrange
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec


class Ring(Part):
    """A ring of boxes that takes the whole cell (= its boxes are read as it is drawn)."""

    name = "ring"
    traits = PartTraits(grounds_inside=True)

    def read(self, spec: Spec, cell: dict, what: str) -> object:
        return cell["ring"]

    def draw(self, page: Page, spec: Spec, read: object, rect: Rect, what: str, room: Room) -> Rect | None:
        arrange.ring(page, spec, rect, arrange.ring_boxes(spec, read, f"{what}, ring"), what, room.seen)
        return None

    def inner_rows(self, cell: dict) -> list[list]:
        items = cell.get("ring")
        return [rows for item in items if (rows := arrange.box_rows(item))] if isinstance(items, list) else []

    def with_inner_rows(self, cell: dict, rows: list[list]) -> dict:
        given = iter(rows)
        return {**cell, "ring": [{**item, "rows": next(given)} if arrange.box_rows(item) else item
                                 for item in cell["ring"]]}
