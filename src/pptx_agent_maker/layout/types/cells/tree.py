"""A tree of boxes in a cell, each box over the ones it leads to (= `tree = { heading, under = [ … ] }`)."""

from __future__ import annotations

from typing import Any

from ...geometry import Rect
from ...parts.page import Page
from ..bodies import arrange
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec


class Tree(Part):
    """A tree the height of its levels, at the top of its cell unless `valign` says otherwise."""

    name = "tree"
    traits = PartTraits(keeps_height=True, stops_short=True, narrows=True)

    def read(self, spec: Spec, cell: dict, what: str) -> Any:
        return arrange.tree_root(spec, cell["tree"], f"{what}, tree")

    def measure(self, page: Page, spec: Spec, read: Any, width: int, what: str) -> int | None:
        return arrange.tree_height(page, read, width)

    def draw(self, page: Page, spec: Spec, read: Any, rect: Rect, what: str, room: Room) -> Rect | None:
        arrange.tree(page, room.stood, read, what)
        return room.stood
