"""Boxes on a ring in a cell, each led to the next by an arrow (= `ring = [ { heading, body }, … ]`)."""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page
from ..bodies import arrange
from ..core.part import Part, Room
from ..core.read import Spec


class Ring(Part):
    """A ring of boxes that takes the whole cell (= its boxes are read as it is drawn)."""

    name = "ring"

    def read(self, spec: Spec, cell: dict, what: str) -> object:
        return cell["ring"]

    def draw(self, page: Page, spec: Spec, read: object, rect: Rect, what: str, room: Room) -> Rect | None:
        arrange.ring(page, rect, arrange.ring_cards(spec, read, f"{what}, ring"), what)
        return None
