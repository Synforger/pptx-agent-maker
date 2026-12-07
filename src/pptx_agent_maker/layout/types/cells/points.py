"""Points in a cell: lines set as a list (= `points = ["…", "…"]`, or one string of lines)."""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec
from ..core.registry import PageTypeError


class Points(Part):
    """A list of lines, the height they wrap to, at the top of their cell unless `valign` says otherwise."""

    name = "points"
    traits = PartTraits(keeps_height=True, stops_short=True, narrows=True)

    def read(self, spec: Spec, cell: dict, what: str) -> list[str]:
        items = cell["points"]
        if isinstance(items, str):
            items = items.split("\n")
        if not isinstance(items, list):
            raise PageTypeError("`points` is a list of lines")
        lines = [str(item) for item in items if str(item).strip()]
        if not lines:
            raise PageTypeError("`points` is empty — drop the cell rather than leaving it blank")
        return lines

    def measure(self, page: Page, spec: Spec, read: list[str], width: int, what: str) -> int | None:
        return page.points_height(width, read)

    def draw(self, page: Page, spec: Spec, read: list[str], rect: Rect, what: str, room: Room) -> Rect | None:
        page.points(room.stood, read)
        return room.stood
