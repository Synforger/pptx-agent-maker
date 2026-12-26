"""Numbered boxes that run across on one page and down on another (= told without stopping a build).

番号の付いた箱・入れ物の並びは、資料の中で 1 つの向きに読ませる。頁ごとに横と縦が変わると、読み手は次の
番号を毎回探す。向きは、番号 (= ①②③ か 1. 2. 3.) で始まる見出しの箱の位置で読み、横一列か縦一列の頁だけを
数える (= 格子に折り返した並びと、同じ番号が 2 度出る頁は数えない)。目次の頁は見ない。言うのは、少ない側の
向きの頁 (= 同数なら、後から違う向きになった頁)。

止めないのは、頁の形が向きを決めることがあるため。案件が `[checks] numbering_way = false` で外せる。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...layout.parts.elements import Text
from .._internal.arrangement import CLOSE, HEADINGS, holder_of, order_number
from .._internal.laid_pages import LaidPage, laid_pages
from ..finding import Finding

if TYPE_CHECKING:
    from ...layout.tokens import Theme
    from ...project.files.manifest import Manifest

NAME = "numbering_way"
STOPS = False

ACROSS, DOWN = "across", "down"


def way(page: LaidPage) -> str:
    """Which way the page's numbered boxes run (= "" when it holds no one line of them)."""
    boxes: list[tuple[int, int, int]] = []
    for each in page.elements:
        if not (isinstance(each, Text) and each.kind in HEADINGS):
            continue
        number = order_number(each.text)
        if number is None:
            continue
        box = holder_of(page.elements, each)
        rect = (box or each).rect
        boxes.append((number, rect.left, rect.top))
    if len(boxes) < 2 or len({number for number, _left, _top in boxes}) != len(boxes):
        return ""
    lefts = [left for _number, left, _top in boxes]
    tops = [top for _number, _left, top in boxes]
    if max(tops) - min(tops) <= CLOSE:
        return ACROSS
    if max(lefts) - min(lefts) <= CLOSE:
        return DOWN
    return ""


def run(manifest: Manifest, theme: Theme | None = None, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    found = [(page, way(page)) for page in laid_pages(manifest, theme) if page.data.get("type") != "agenda"]
    found = [(page, which) for page, which in found if which]
    if len({which for _page, which in found}) < 2:
        return []
    ways = [which for _page, which in found]
    other = DOWN if ways[0] == ACROSS else ACROSS
    most = other if ways.count(other) > ways.count(ways[0]) else ways[0]
    usual = next(page.number for page, which in found if which == most)
    return [Finding(NAME, page.number, page.title,
                    f"the numbered boxes run {which} here and {most} on page {usual} — keep one way in a deck")
            for page, which in found if which != most]
