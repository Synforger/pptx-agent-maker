"""A tree of boxes in a cell, each box over the ones it leads to (= `tree = { heading, rows, children = [ … ] }`).

箱は字の下に段 (= `rows`) を持てる。中の段は箱の地の上に在る (= 濃い地の箱の中の字は、箱を描く時に止める)。
中の段の並びは、根から深さ優先で、親を子より先に数える (= `inner_rows` と `with_inner_rows` が同じ順で歩く)。
"""

from __future__ import annotations

from typing import Any, Iterator

from ...geometry import Rect
from ...parts.page import Page
from ..bodies import arrange
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec


class Tree(Part):
    """A tree the height of its levels, at the top of its cell unless `valign` says otherwise."""

    name = "tree"
    traits = PartTraits(keeps_height=True, stops_short=True, narrows=True, grounds_inside=True)

    def read(self, spec: Spec, cell: dict, what: str) -> Any:
        return arrange.tree_root(spec, cell["tree"], f"{what}, tree")

    def measure(self, page: Page, spec: Spec, read: Any, width: int, what: str) -> int | None:
        return arrange.tree_height(page, spec, read, width)

    def draw(self, page: Page, spec: Spec, read: Any, rect: Rect, what: str, room: Room) -> Rect | None:
        arrange.tree(page, spec, room.stood, read, what, room.seen)
        return room.stood

    def inner_rows(self, cell: dict) -> list[list]:
        return [rows for item in _boxes(cell.get("tree")) if (rows := arrange.box_rows(item))]

    def with_inner_rows(self, cell: dict, rows: list[list]) -> dict:
        given = iter(rows)

        def swapped(item):
            if not isinstance(item, dict):
                return item
            out = {**item, "rows": next(given)} if arrange.box_rows(item) else dict(item)
            if isinstance(item.get("children"), list):
                out["children"] = [swapped(child) for child in item["children"]]
            return out

        return {**cell, "tree": swapped(cell["tree"])}


def _boxes(item) -> Iterator[dict]:
    """Every box of a tree as written, the root first and each box before its children."""
    if not isinstance(item, dict):
        return
    yield item
    children = item.get("children")
    for child in children if isinstance(children, list) else []:
        yield from _boxes(child)
