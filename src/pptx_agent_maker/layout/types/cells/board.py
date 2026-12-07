"""A `board` in a cell: its table, laid the way a `table` cell lays it.

頁の型の `board` は、表を頁の表の帯に描くので、型の描き手は何も描かない (= マスはその帯を持たない)。そこで
マスの `board` は `table` のマスへ言い換え、表の部品に測らせて描かせる。`board` は `table_columns` と `valign` を
読まない (= 頁の型の `board` が読まないキーは、マスでも止める)。
"""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page
from ..core.part import Part, Room
from ..core.read import Spec
from ..core.registry import PageTypeError
from .table import Table, TableRead

#: 言い換えた先の部品 (= 表のマスと同じに測って描く)
TABLE = Table()


class Board(Part):
    """The table of a `board`, measured and drawn by the table part."""

    name = "board"

    def read(self, spec: Spec, cell: dict, what: str) -> TableRead:
        return TABLE.read(spec, _table_cell(cell), what)

    def measure(self, page: Page, spec: Spec, read: TableRead, width: int, what: str) -> int | None:
        return TABLE.measure(page, spec, read, width, what)

    def draw(self, page: Page, spec: Spec, read: TableRead, rect: Rect, what: str, room: Room) -> Rect | None:
        return TABLE.draw(page, spec, read, rect, what, room)


def _table_cell(cell: dict) -> dict:
    """The cell a `board` is: the same cell with its `board` written as the `table` it holds."""
    board = cell["board"]
    if not isinstance(board, dict) or "table" not in board:
        raise PageTypeError("`board` is a table of that type's own key — `table`")
    unknown = sorted(board.keys() - {"table"})
    if unknown:
        raise PageTypeError(f"board does not take {', '.join(unknown)} inside a cell (= it reads table)")
    return {**{key: value for key, value in cell.items() if key != "board"}, "table": board["table"]}
