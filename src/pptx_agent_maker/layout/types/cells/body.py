"""A whole page type laid into one cell, written the way that type is written (= `flow = { stages = [ … ] }`).

型の描き手 (= `core/registry.py` の `TYPES`。木に割れない `timeline` は `DRAWERS`) をそのまま呼ぶ。型は 1 つの包みに 6 つ登録する (= `figures`・
`figure_grid`・`flow`・`roadmap`・`timeline`・`agenda`)。`board` は描き手が何も描かない型なので `board.py`。
"""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page
from ..core.part import Part, Room
from ..core.read import Spec
from ..core.registry import DRAWERS, TYPES, PageTypeError


class Body(Part):
    """One page type in a cell, taking the whole cell (= what it holds is read as it is drawn)."""

    def __init__(self, name: str) -> None:
        self.name = name

    def read(self, spec: Spec, cell: dict, what: str) -> object:
        return cell[self.name]

    def draw(self, page: Page, spec: Spec, read: object, rect: Rect, what: str, room: Room) -> Rect | None:
        if not isinstance(read, dict):
            raise PageTypeError(f"`{self.name}` is a table of that type's own keys")
        filler, needs, takes = DRAWERS[self.name] if self.name in DRAWERS else TYPES[self.name][:3]
        missing = sorted(needs - read.keys())
        if missing:
            raise PageTypeError(f"{self.name}: missing {', '.join(missing)} — this type is not that part without it")
        unknown = sorted(read.keys() - needs - takes)
        if unknown:
            raise PageTypeError(
                f"{self.name}: does not take {', '.join(unknown)} inside a cell (= it reads "
                f"{', '.join(sorted(needs | takes))}; cards, tables and words go in cells of their own)")
        filler(page, Spec(read, spec.asset, spec.aspect, spec.theme), rect)
        return None
