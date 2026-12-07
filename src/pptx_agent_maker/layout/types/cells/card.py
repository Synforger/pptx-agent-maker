"""A card in a cell: a box with its heading and words (= `card = { heading = "…", body = "…" }`).

字の分の高さを持ち、同じ段のカードは段の高さに揃う。頁の高さを使う資料では、置かれたマスの高さを使い切る。
"""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Card as BoxCard
from ...parts.page import Page
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec, read_card
from ..core.stack import card_height


class Card(Part):
    """One card, the size of its words (= the whole cell in a deck that uses the page's height)."""

    name = "card"
    traits = PartTraits(stops_short=True, narrows=True, fills_cell=True)

    def read(self, spec: Spec, cell: dict, what: str) -> BoxCard:
        return read_card(spec, cell["card"], f"{what}, card")

    def measure(self, page: Page, spec: Spec, read: BoxCard, width: int, what: str) -> int | None:
        return card_height(page, [read], width, 1)

    def draw(self, page: Page, spec: Spec, read: BoxCard, rect: Rect, what: str, room: Room) -> Rect | None:
        box = rect if room.own_row or page.theme.box_height == "page" else room.stood
        page.boxes(box, [read], top=room.by_panel)
        return box

    def own_ground(self, read: BoxCard) -> bool:
        return True
