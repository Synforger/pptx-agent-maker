"""A chart in a cell, read and drawn the way a `chart` page reads and draws its body (= `chart = { kind, … }`).

`align_to = "<表のマスの id>"` を書いた縦棒か折れ線は、項目を、すぐ上か下の段の表の値の列の中心に揃える
(= 描き方は `bodies/chart/aligned.py`)。ここは、その表を頁のマスの並び (= `room.seen`) から引き、置き場を確かめ、
列の位置を渡す。段の組み方は描く前に全部の段のマスを並びに足すので、上の段のグラフも下の表を引ける。格子の
マスは描く前に足されないので、`align_to` を書けない。
"""

from __future__ import annotations

from types import MappingProxyType
from typing import NamedTuple

from ...geometry import Rect
from ...parts.page import Page
from ..bodies.chart import place_chart
from ..core.part import PARTS, LaidCell, Part, Room, held
from ..core.read import Spec
from ..core.registry import PageTypeError
from ..core.rows import drawn_frame
from .table import value_columns

#: 格子のマスだけが書くキー (= `align_to` と一緒に書けない)
GRID_KEYS = ("at", "span")


class ChartRead(NamedTuple):
    """What a chart cell wrote: the chart as written (= read as it is drawn), and the table cell it aligns to."""

    written: object
    align_to: str | None


class Chart(Part):
    """A chart that takes the whole cell (= its numbers are read as it is drawn)."""

    name = "chart"
    keys = MappingProxyType({"align_to": "belongs to a chart"})

    def read(self, spec: Spec, cell: dict, what: str) -> ChartRead:
        if "align_to" not in cell:
            return ChartRead(cell["chart"], None)
        target = cell["align_to"]
        if not isinstance(target, str) or not target.strip():
            raise PageTypeError(f"`align_to` is the `id` of the table cell whose columns the bars stand over, "
                                f"not {target!r}")
        if any(key in cell for key in GRID_KEYS):
            raise PageTypeError("`align_to` stands a chart over a table in the row right above or below it, and a "
                                "cell on a grid is not in a row — lay the chart and the table in `rows`")
        return ChartRead(cell["chart"], target)

    def draw(self, page: Page, spec: Spec, read: ChartRead, rect: Rect, what: str, room: Room) -> Rect | None:
        columns = None if read.align_to is None else _columns(page, spec, read.align_to, rect, room.seen, what)
        place_chart(page, spec, read.written, rect, f"{what}, chart", aligned=columns)
        return None


def _columns(page: Page, spec: Spec, target: str, rect: Rect, seen: list[LaidCell], what: str) -> list[tuple[int, int]]:
    """The value columns of the table cell named `target`, refused unless it is a table in the row right above or below."""
    laid = next((each for each in seen if each.cell_id == target), None)
    table = _cell_named(spec.data, target)
    if laid is None or table is None:
        raise PageTypeError(f"`align_to` is {target!r}, and no cell of the page has that `id`")
    if "table" not in table:
        raise PageTypeError(f"`align_to` is {target!r}, a cell that holds a {held(table).name} — it names a "
                            "cell that holds a `table`")
    upper, lower = (rect, laid.rect) if rect.bottom <= laid.rect.top else (laid.rect, rect)
    between = [each for each in seen if each.rect.top >= upper.bottom and each.rect.bottom <= lower.top
               and each.rect.left < rect.right and rect.left < each.rect.right]
    if upper.bottom > lower.top or between:
        raise PageTypeError(f"`align_to` is {target!r}, and that table is not in the row right above or below "
                            "this chart — put the chart in the row next to the table")
    return value_columns(page, spec, table, drawn_frame(seen, target), f"{what}: `align_to` {target!r}")


def _cell_named(written: object, target: str) -> dict | None:
    """The cell of the page as written whose `id` is `target` (= None when there is none)."""
    if isinstance(written, dict):
        if written.get("id") == target and any(name in written for name in PARTS):
            return written
        written = list(written.values())
    if isinstance(written, list):
        return next((found for found in (_cell_named(value, target) for value in written) if found is not None), None)
    return None
