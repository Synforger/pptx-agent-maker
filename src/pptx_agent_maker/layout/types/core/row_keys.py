"""The keys a row of `compose` writes for how it is set, and the width a cell takes from its words: `gap`, `above`, `snug`, `match`, `weight = "content"`.

段が `cells` と `weight` のほかに書ける鍵を読み、止める文を 1 か所で持つ。呼ぶのは組み方 (`core/rows.py`)。
部品の名前も要素も知らず、段の鍵と数だけを扱う (= 部品を呼ぶ読みは `core/rows.py` が持つ)。

* `gap` = その段のマスの間、`above` = その段の上の間 (= 前の段との間)。値は `"s"`・`"m"`・`"l"` で、使い方の
  `gap_s`・`gap_m`・`gap_l`。書かなければ今の `gap_x` (= マスの間) と `gap_y` (= 段の間)
* `snug = true` = その段は、前の段が置いた全部の要素の一番下から始まる (= 本体が枠を使い切らなくても、下に続く物が
  本体のすぐ下に付く)
* `match = "<組の名>"` = 同じ名の段は、その中で一番高い段の高さになる
* マスの `weight = "content"` = そのマスは、中身の一番長い行の幅を取る (= 残りの幅を比で分け合うマスの前に取る)
"""

from __future__ import annotations

from typing import Any

from ...geometry import Rect
from ...parts.page import Page
from .registry import PageTypeError

#: 段が書ける鍵 (= `cells` と、高さの比 `weight` と、間隔・詰め・高さをそろえる組)
ROW_KEYS = frozenset({"cells", "weight", "gap", "above", "snug", "match"})
#: 間隔の言い方と、使い方の間隔の名前
GAP_SIZES = {"s": "gap_s", "m": "gap_m", "l": "gap_l"}
#: マスの `weight` に書ける、中身の幅を取る言い方
CONTENT = "content"


def read_gap(page: Page, item: dict, key: str, unsaid: int, what: str) -> int:
    """The gap a row says (= `gap`, `above`: one of `GAP_SIZES`), or `unsaid` when it says none."""
    if key not in item:
        return unsaid
    written = item[key]
    if not isinstance(written, str) or written not in GAP_SIZES:
        raise PageTypeError(f"{what}: `{key}` is one of {', '.join(repr(size) for size in GAP_SIZES)} "
                            f"(= the deck's gap_s, gap_m, gap_l), not {written!r}")
    return getattr(page.theme.spacing, GAP_SIZES[written])


def row_gap(page: Page, row: dict, unsaid: int, what: str) -> int:
    """The gap between the cells of a row: its `gap`, else `unsaid` (= the deck's `gap_x`)."""
    return read_gap(page, row, "gap", unsaid, what)


def row_gaps(page: Page, rows: list[dict], unsaid: int, where: str) -> list[int]:
    """The gap above each row, the first row's being 0: its `above`, else `unsaid` (= the deck's `gap_y`)."""
    return [0, *(read_gap(page, row, "above", unsaid, f"{where}: row {number}")
                 for number, row in enumerate(rows[1:], start=2))]


def read_snug(row: dict, number: int, has_weight: bool, where: str) -> bool:
    """Whether a row stands under what the rows above it placed (= `snug = true`); the ways it cannot are refused."""
    if "snug" not in row:
        return False
    what = f"{where}: row {number}"
    if not isinstance(row["snug"], bool):
        raise PageTypeError(f"{what}: `snug` is true or false, not {row['snug']!r}")
    if not row["snug"]:
        return False
    if number == 1:
        raise PageTypeError(f"{what}: `snug` stands a row under what the rows above it placed, and the first row has none above it")
    if has_weight:
        raise PageTypeError(f"{what}: `snug` and `weight` ask two things of one row — `snug` stands at the height of the row's "
                            "words, `weight` shares the rest")
    return True


def read_match(row: dict, what: str) -> str | None:
    """The name of the group of rows a row is as tall as (= `match`), or None for a row in none."""
    if "match" not in row:
        return None
    written = row["match"]
    if not isinstance(written, str) or not written.strip():
        raise PageTypeError(f"{what}: `match` is the name of a group of rows that stand as tall as the tallest of them, "
                            f"as in match = \"cards\", not {written!r}")
    return written


def matched(rows: list[dict], heights: list[int | None], where: str) -> list[int | None]:
    """The heights of the rows with every group of `match` raised to its tallest row (= a row in no group keeps its own).

    組に入れるのは、中身の言葉の高さで立つ段だけ (= 残りを分け合う段は、組の最大が決まらない)。
    """
    names = [read_match(row, f"{where}: row {number}") for number, row in enumerate(rows, start=1)]
    groups: dict[str, list[int]] = {}
    for number, (name, height) in enumerate(zip(names, heights), start=1):
        if name is None:
            continue
        if height is None:
            raise PageTypeError(f"{where}: row {number} is in the `match` group {name!r} and shares the rest of the height "
                                "— a group of rows is as tall as its tallest row, and a row that shares the rest has no "
                                "height of its own to match")
        groups.setdefault(name, []).append(height)
    return [height if name is None else max(groups[name]) for name, height in zip(names, heights)]


def lay_columns(width: int, gap: int, shares: list[float], widths: list[int | None], what: str) -> list[Rect]:
    """The columns of a row: the cells that take `widths` (= None for the others) at their width, the rest sharing what is left.

    横幅を取るマスが無ければ、全部のマスが比で分け合う (= 今の割り方そのまま)。取るマスは書いた順に左から並び、
    間は `gap`。残りは、比のマスどうしが比で分け合う (= 最後のマスが端数を持つ)。
    """
    if all(taken is None for taken in widths):
        return Rect(0, 0, width, 1).columns(shares, gap=gap)
    rest = width - sum(taken for taken in widths if taken is not None) - gap * (len(widths) - 1)
    sharing = [share for share, taken in zip(shares, widths) if taken is None]
    if sharing and rest < 1:
        raise PageTypeError(f"{what}: the cells that take the width of their words leave the others {rest} EMU of "
                            f"the {width} — shorter words, or fewer cells beside them")
    parts: Any = iter(Rect(0, 0, max(rest, 1), 1).columns(sharing, gap=0) if sharing else [])
    columns, left = [], 0
    for taken in widths:
        size = taken if taken is not None else next(parts).width
        columns.append(Rect(left, 0, size, 1))
        left += size + gap
    return columns
