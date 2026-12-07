"""A card in a cell: a box with its heading and words, and the rows of cells it may hold under them.

`card = { heading = "…", body = "…" }`。字の分の高さを持ち、同じ段のカードは段の高さに揃う。頁の高さを使う資料では、
置かれたマスの高さを使い切る。

`rows` を書いたカードは、見出しと字を上に置き (= どの資料でも上から)、その下の箱の内側に段を組む (= 中は頁の段と
同じ書き方で、どの部品も置ける)。高さは見出しと字の分と中の段の合計で、中に残りを取る段 (= 絵・グラフ・型) が
在れば、カードは残りを取る。中の段の数え方と置き方は `core/rows.py` の `box_height`・`place_box`。
"""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec, read_box
from ..core.rows import Box, box_height, place_box


class Card(Part):
    """One card, the size of its words and the rows it holds (= the whole cell in a deck that uses the page's height)."""

    name = "card"
    traits = PartTraits(stops_short=True, narrows=True, fills_cell=True, grounds_inside=True)

    def read(self, spec: Spec, cell: dict, what: str) -> Box:
        where = f"{what}, card"
        card, rows = read_box(spec, cell["card"], where, holds_rows=True)
        return Box(card, rows, where)

    def measure(self, page: Page, spec: Spec, read: Box, width: int, what: str) -> int | None:
        return box_height(page, spec, read, width)

    def draw(self, page: Page, spec: Spec, read: Box, rect: Rect, what: str, room: Room) -> Rect | None:
        box = rect if room.own_row or page.theme.box_height == "page" else room.stood
        if read.rows:
            place_box(page, spec, read, box, room.seen)
        else:
            page.boxes(box, [read.card], top=room.by_panel)
        return box

    def own_ground(self, read: Box) -> bool:
        return True

    def aligns_beside(self, read: Box) -> bool:
        # 段を持つカードは字を上から置くので、並ぶカードの字もその見出しと同じ上端に揃える
        return bool(read.rows)

    def inner_rows(self, cell: dict) -> list[list]:
        card = cell.get("card")
        rows = card.get("rows") if isinstance(card, dict) else None
        return [rows] if isinstance(rows, list) and rows else []

    def with_inner_rows(self, cell: dict, rows: list[list]) -> dict:
        (inside,) = rows
        return {**cell, "card": {**cell["card"], "rows": inside}}
