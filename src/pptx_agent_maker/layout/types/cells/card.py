"""A card in a cell: a box with its heading and words, and the rows of cells it may hold under them.

`card = { heading = "…", body = "…" }`。字の分の高さを持ち、同じ段のカードは段の高さに揃う。頁の高さを使う資料では、
置かれたマスの高さを使い切る。

マスの `fit = true` は、カードが中の段を `fit` で数えた高さ (= 絵は幅 ÷ 縦横比) で立つ (= 流れ図のノード。中の段が残りを
取れない)。入らない時は、組み方が中の絵を縮めて入れる (= 下限は字と自分の高さの段と、絵に 0 を配った高さ。高さと下限の
差の比で配る)。幅から高さが決まらない部品 (= グラフ・輪・重なり・型) と凡例のマスと `id` のあるマスは、中に置けない。

`rows` を書いたカードは、見出しと字を上に置き (= どの資料でも上から)、その下の箱の内側に段を組む (= 中は頁の段と
同じ書き方で、どの部品も置ける)。高さは見出しと字の分と中の段の合計で、中に残りを取る段 (= 絵・グラフ・型) が
在れば、カードは残りを取る。中の段の数え方と置き方は `core/rows.py` の `box_height`・`place_box`。
"""

from __future__ import annotations

from types import MappingProxyType

from ...geometry import Rect
from ...parts.page import Page
from ..core.part import Part, PartTraits, Room
from ..core.frame import no_legend
from ..core.read import Spec, read_box
from ..core.registry import PageTypeError
from ..core.rows import Box, box_height, fitted_box_height, place_box


class Card(Part):
    """One card, the size of its words and the rows it holds (= the whole cell in a deck that uses the page's height)."""

    name = "card"
    keys = MappingProxyType({"fit": "belongs to a card"})
    traits = PartTraits(stops_short=True, narrows=True, fills_cell=True, grounds_inside=True)

    def read(self, spec: Spec, cell: dict, what: str) -> Box:
        where = f"{what}, card"
        card, rows = read_box(spec, cell["card"], where, holds_rows=True)
        fit = cell.get("fit", False)
        if not isinstance(fit, bool):
            raise PageTypeError(f"{what}: `fit` is true or false, not {fit!r}")
        if fit:
            no_legend(spec, rows, where, "card that is as tall as what it holds")
        return Box(card, rows, where, fit)

    def measure(self, page: Page, spec: Spec, read: Box, width: int, what: str) -> int | None:
        if read.fit:
            return fitted_box_height(page, spec, read, width)
        return box_height(page, spec, read, width)

    def least(self, page: Page, spec: Spec, read: Box, width: int, what: str) -> int | None:
        return fitted_box_height(page, spec, read, width, least=True) if read.fit else None

    def draw(self, page: Page, spec: Spec, read: Box, rect: Rect, what: str, room: Room) -> Rect | None:
        box = rect if room.own_row or page.theme.box_height == "page" else room.stood
        if read.rows:
            seen: list = []
            place_box(page, spec, read, box, seen, fitting=read.fit)
            if read.fit:
                named = [name for name, _cell, _blank, _ends in seen if name is not None]
                if named:
                    raise PageTypeError(f"{read.where}: `id = {named[0]!r}` names a cell an arrow can reach, and a card "
                                        "that is as tall as what it holds draws no arrows to the cells inside it — "
                                        "leave the `id` out")
            room.seen.extend(seen)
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
