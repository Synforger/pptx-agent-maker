"""A grid in a cell of a grid: columns and rows of its own, cells on them, backdrops under them.

`grid = { columns = [1, 1], rows = [1, 2] }` と `cells = [ { at = [1, 1], card = … }, … ]` (= 頁の格子と同じ書き方)、
任意の `backdrops`。中の格子は、外のマスが寄せた枠をそのまま割る (= 寄せ幅 0)。ただし背景の有る升を覆うマスは、
覆う範囲の四方から `gap_m` の `GRID_INSET` だけ内へ寄せる (= 背景の縁が見える。段の背景と同じ決まり)。組み方は
`core/grid.py` の `lay_cells`。

段のマスにも置ける (= 流れ図の揃えた形と下向きは、本体を 1 つの段に取る 1 マスの中に格子を持つ。寄せ幅 0 で、段のマスの
矩形をそのまま割る)。⚠ **入れ子は 2 段まで** (= 中の格子のマスは格子を持てない)。重ねる部品には置けない (= `core/rows.py` が
止める)。
"""

from __future__ import annotations

from types import MappingProxyType

from ...geometry import Rect
from ...parts.page import Page
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec
from ..core.registry import PageTypeError
from ..core.grid import lay_cells
from ..core.rows import GRID_INSET


class Grid(Part):
    """Cells on a grid inside one cell of the page's grid, laid out the way the page's grid is."""

    name = "grid"
    keys = MappingProxyType({"cells": "belong to a grid", "backdrops": "belong to a grid"})
    traits = PartTraits()

    def read(self, spec: Spec, cell: dict, what: str) -> dict:
        cells = cell.get("cells")
        if not isinstance(cells, list) or not cells:
            raise PageTypeError("a `grid` in a cell is filled by its `cells` — write cells = [ { at = [1, 1], … } ], "
                                "each with its `at` (= [row, column] of this grid)")
        if any(isinstance(inner, dict) and "grid" in inner for inner in cells):
            raise PageTypeError("a cell of a grid in a cell holds no grid of its own — grids nest two deep at most; "
                                "give the outer grid more columns or rows instead")
        return cell

    def draw(self, page: Page, spec: Spec, read: dict, rect: Rect, what: str, room: Room) -> Rect | None:
        on_backdrop = round(page.theme.spacing.gap_m * GRID_INSET)
        lay_cells(page, spec, read["grid"], read["cells"], read.get("backdrops"), rect, what, (0, on_backdrop),
                  room.seen)
        return None

    def inner_rows(self, cell: dict) -> list[list]:
        # 格子のマスは段ではないが、1 つの段に並べて返す (= 凡例の数え方・recipe の展開・重ねる部品の検査が中を歩く)
        cells = cell.get("cells")
        return [[{"cells": cells}]] if isinstance(cells, list) and cells else []

    def with_inner_rows(self, cell: dict, rows: list[list]) -> dict:
        ((row,),) = rows
        return {**cell, "cells": row["cells"]}
