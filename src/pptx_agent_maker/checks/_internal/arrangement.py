"""How the things placed on a page stand to each other: who holds whom, which share a row, which words name a thing.

呼ぶのは `declared/` の、置かれた物を見る検査。計算だけで、file も状態も読まない。
"""

from __future__ import annotations

import re

from ...layout.geometry import Rect, cm
from ...layout.parts.elements import Bar, Chart, Element, Figure, Fill, Text

#: 揃っていると数えるずれ、と同じ位置と数える隙間
CLOSE = cm(0.3)
#: 「すぐ上 (下)」と数える隙間の上限
NEAR = cm(1.0)
#: 名前として読む文の長さの上限 (= これより長いか、句点を持つ文は、名前でなく文章)
NAME_LENGTH = 40
#: 中に物を持てる箱の地の種類
HOLDERS = ("panel", "box", "numbered_card")
#: 箱と入れ物の見出しの種類
HEADINGS = ("panel_heading", "box_heading")
#: 名前を書ける字の種類 (= 題・帯・出所・読み方・箱の本文は、隣の物の名前ではない)
NAMING = (*HEADINGS, "text", "label", "stage", "caption", "numbered_name")
#: 表のセルに重ねた部品の印 (= 表の行と列が名前を持つ)
IN_A_CELL = "cell-part"

_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
_NUMBERED = re.compile(rf"^\s*(?:([{_CIRCLED}])|(\d{{1,2}})[.．](?!\d))")


def pictures(elements) -> list[Figure]:
    """The pictures of a page (= not the icons, the ones laid over a table's cells, or the ones inside a timeline's bar).

    表のセルと線表の棒の中の絵は、置き場の形を書く人が決めない (= 行の高さと棒の中の区画が決める)。
    """
    bars = [each.rect for each in elements if isinstance(each, Bar) and each.kind == "bar"]
    return [each for each in elements if isinstance(each, Figure) and each.kind == "figure"
            and each.tag != IN_A_CELL and not any(holds(bar, each.rect) for bar in bars)]


def charts(elements) -> list[Chart]:
    """The charts of a page (= not the small ones laid over a table's cells)."""
    return [each for each in elements if isinstance(each, Chart) and each.tag != IN_A_CELL]


def row_of(where: str) -> str:
    """The row a part stands in, as its place in the declaration says it (= two parts of one row say the same)."""
    head, separator, _cell = where.rpartition("cells.")
    return head if separator else where


def holds(outer: Rect, inner: Rect) -> bool:
    return (outer.left <= inner.left + CLOSE and outer.top <= inner.top + CLOSE
            and inner.right <= outer.right + CLOSE and inner.bottom <= outer.bottom + CLOSE)


def holder_of(elements, inner: Element) -> Fill | None:
    """The smallest box or panel a thing stands in (= None when it stands on the page)."""
    around = [each for each in elements
              if isinstance(each, Fill) and each.kind in HOLDERS and holds(each.rect, inner.rect)]
    return min(around, key=lambda each: each.rect.width * each.rect.height, default=None)


def headed(elements, inner: Element) -> list[Fill]:
    """The boxes and panels round a thing that carry a heading above it."""
    found = []
    for box in elements:
        if not (isinstance(box, Fill) and box.kind in HOLDERS and holds(box.rect, inner.rect)):
            continue
        if any(isinstance(each, Text) and each.kind in HEADINGS and holds(box.rect, each.rect)
               and each.rect.top <= inner.rect.top for each in elements):
            found.append(box)
    return found


def is_name(text: str) -> bool:
    """Whether words read as a name (= short, and not a sentence)."""
    return 0 < len(text.strip()) <= NAME_LENGTH and "。" not in text and not text.rstrip().endswith(". ")


def _across(a: Rect, b: Rect) -> bool:
    return a.left < b.right and b.left < a.right


def name_above(elements, rect: Rect, *, within: int | None = NEAR) -> bool:
    """Whether a name stands above the rect, in its column (= `within` None takes it however far above)."""
    return any(isinstance(each, Text) and each.kind in NAMING and is_name(each.text) and _across(each.rect, rect)
               and each.rect.top < rect.top and each.rect.bottom <= rect.top + CLOSE
               and (within is None or rect.top - each.rect.bottom <= within) for each in elements)


def name_below(elements, rect: Rect) -> bool:
    return any(isinstance(each, Text) and each.kind in NAMING and is_name(each.text) and _across(each.rect, rect)
               and -CLOSE <= each.rect.top - rect.bottom <= NEAR for each in elements)


def order_number(text: str) -> int | None:
    """The number of a reading order a heading starts with (= ① or 1.), or None."""
    found = _NUMBERED.match(text)
    if not found:
        return None
    return _CIRCLED.index(found.group(1)) + 1 if found.group(1) else int(found.group(2))
