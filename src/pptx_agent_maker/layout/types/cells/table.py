"""A table in a cell, its columns split by the words in them or by `table_columns` (= the shares, one a column).

`table_columns` は、1 つの表を区切りごとに 2 つのマスに割った時に、上と下の列を揃える。
"""

from __future__ import annotations

from types import MappingProxyType

from ...geometry import Rect
from ...parts.page import Page
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec, read_table, read_table_columns

#: 表のマスが読んだ物 (= 行と、列の幅の比。比は書かなければ None)
TableRead = tuple[list[list[str]], tuple[float, ...] | None]


class Table(Part):
    """A table the height of its rows, at the top of its cell unless `valign` says otherwise."""

    name = "table"
    keys = MappingProxyType({"table_columns": "belongs to a table"})
    traits = PartTraits(keeps_height=True)

    def read(self, spec: Spec, cell: dict, what: str) -> TableRead:
        rows = read_table(cell["table"], f"{what}: table", spec.asset)
        return rows, read_table_columns(cell.get("table_columns"), rows, what)

    def measure(self, page: Page, spec: Spec, read: TableRead, width: int, what: str) -> int | None:
        rows, shares = read
        theme = page.theme
        return theme.table_height(rows, theme.column_widths(rows, width, shares))

    def draw(self, page: Page, spec: Spec, read: TableRead, rect: Rect, what: str, room: Room) -> Rect | None:
        rows, shares = read
        page.table(room.stood, rows, shares=shares)
        return room.stood
