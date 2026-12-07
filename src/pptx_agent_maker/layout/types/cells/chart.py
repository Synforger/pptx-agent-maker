"""A chart in a cell, read and drawn the way a `chart` page reads and draws its body (= `chart = { kind, … }`)."""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page
from ..bodies.chart import place_chart
from ..core.part import Part, Room
from ..core.read import Spec


class Chart(Part):
    """A chart that takes the whole cell (= its numbers are read as it is drawn)."""

    name = "chart"

    def read(self, spec: Spec, cell: dict, what: str) -> object:
        return cell["chart"]

    def draw(self, page: Page, spec: Spec, read: object, rect: Rect, what: str, room: Room) -> Rect | None:
        place_chart(page, spec, read, rect, f"{what}, chart")
        return None
