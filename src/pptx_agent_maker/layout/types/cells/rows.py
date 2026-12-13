"""Rows nested in a cell: a part, then the next under it (= `rows = [ { cells = [ … ] }, … ]` in a cell).

中の段は頁の段と同じ組み方 (= `core/rows.py`) で割る。中のマスの `id` も `links` に使える。
"""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec
from ..core.rows import rows_floor, rows_height, rows_least, stack


class Rows(Part):
    """Rows of cells inside one cell, laid out the way the rows of the page are."""

    name = "rows"
    traits = PartTraits(narrows=True)

    def read(self, spec: Spec, cell: dict, what: str) -> list:
        return cell["rows"]

    def measure(self, page: Page, spec: Spec, read: list, width: int, what: str) -> int | None:
        return rows_height(page, spec, read, width, what)

    def fit(self, page: Page, spec: Spec, read: list, width: int, what: str) -> int | None:
        return rows_height(page, spec, read, width, what, fitting=True)

    def floor(self, page: Page, spec: Spec, read: list, width: int, what: str) -> int | None:
        return rows_floor(page, spec, read, width, what)

    def least(self, page: Page, spec: Spec, read: list, width: int, what: str) -> int | None:
        return rows_least(page, spec, read, width, what)

    def draw(self, page: Page, spec: Spec, read: list, rect: Rect, what: str, room: Room) -> Rect | None:
        stack(page, spec, read, rect, what, room.seen)
        return None

    def inner_rows(self, cell: dict) -> list[list]:
        rows = cell.get("rows")
        return [rows] if isinstance(rows, list) and rows else []

    def with_inner_rows(self, cell: dict, rows: list[list]) -> dict:
        (inside,) = rows
        return {**cell, "rows": inside}
