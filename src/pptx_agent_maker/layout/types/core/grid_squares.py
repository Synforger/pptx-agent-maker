"""The squares of a grid: which squares a cell covers, the room kept round it, and the widths of columns that hold what they have to.

格子の升の数え方 (= 純粋な幾何。部品も頁も知らない)。呼ぶのは格子の組み方 (`core/grid.py` の `lay_cells`・
`_content_rows`・入る列の比の探索)。升は (行, 列) の組で 0 から、`at`・`span` は 1 から。
"""

from __future__ import annotations

from ...geometry import Rect
from .registry import PageTypeError


def widths_near(written: list[int], needs: list[tuple[int, int, int]]) -> list[float] | None:
    """Widths of the columns that hold every need and are the nearest to the written ones; None when the body is too narrow.

    `needs` = (first column, last column, the width that span has to add up to). 足りない列は要る幅まで上げ、その
    ぶんは余裕のある列から、余裕に比例して取る (= 余裕の無い列は動かない)。複数の列をまたぐマスは、足りない
    ぶんをまたぐ列に今の幅の比で足す。一度満たした要りようは下げた幅で崩れない (= 下限として残る)ので、
    マスの数を超えて回らない。
    """
    floors = [0.0] * len(written)
    for _ in range(len(needs) + 1):
        widths = shifted_widths(written, floors)
        if widths is None:
            return None
        short = [(first, last, need - sum(widths[first:last + 1])) for first, last, need in needs
                 if sum(widths[first:last + 1]) < need]
        if not short:
            return widths
        for first, last, lack in short:
            held = sum(widths[first:last + 1])
            for column in range(first, last + 1):
                floors[column] = max(floors[column], widths[column] + lack * widths[column] / held)
    return None


def shifted_widths(written: list[int], floors: list[float]) -> list[float] | None:
    """The written widths with every column below its floor raised to it, the same width taken off the columns above theirs; None when they cannot."""
    raised = sum(max(floor - width, 0) for width, floor in zip(written, floors))
    slack = [max(width - floor, 0) for width, floor in zip(written, floors)]
    if raised > sum(slack) + 1e-6:
        return None
    if not raised:
        return [float(width) for width in written]
    return [floor if width < floor else width - raised * spare / sum(slack)
            for width, floor, spare in zip(written, floors, slack)]


def span_of(item: dict, rows: int, columns: int, what: str) -> tuple[tuple[int, int], tuple[int, int]]:
    """The first and the last (row, column) a cell or a backdrop covers, from 0: `at = [row, column]`, `span = [rows, columns]`."""
    at = read_pair(item, "at", None, what, "the row and the column of its top left corner, from 1, as in at = [1, 2]")
    span = read_pair(item, "span", (1, 1), what, "how many rows and how many columns it covers, as in span = [2, 1] "
                 "(= 1 and 1 when left out)")
    last = (at[0] + span[0] - 2, at[1] + span[1] - 2)
    for number, (name, bound) in enumerate((("row", rows), ("column", columns))):
        if last[number] >= bound:
            raise PageTypeError(f"{what}: covers {name} {last[number] + 1}, and the grid has {bound} {name}s — "
                                f"`at` and `span` stay inside it")
    return (at[0] - 1, at[1] - 1), last


def read_pair(item: dict, key: str, unsaid: tuple[int, int] | None, what: str, means: str) -> tuple[int, int]:
    """Two whole numbers from 1 (= `at`, `span`); `unsaid` when it is left out (= required when that is None)."""
    if key not in item:
        if unsaid is None:
            raise PageTypeError(f"{what} has no `{key}` — it is {means}")
        return unsaid
    written = item[key]
    if (not isinstance(written, list) or len(written) != 2
            or any(isinstance(number, bool) or not isinstance(number, int) or number < 1 for number in written)):
        raise PageTypeError(f"{what}: `{key}` is {means}, not {written!r}")
    return written[0], written[1]


def squares_of(first: tuple[int, int], last: tuple[int, int]) -> set[tuple[int, int]]:
    """The squares of a grid from `first` to `last` (= (row, column), from 0, both in)."""
    return {(row, column) for row in range(first[0], last[0] + 1) for column in range(first[1], last[1] + 1)}


def cell_inset(first: tuple[int, int], last: tuple[int, int], backed: set[tuple[int, int]],
                insets: tuple[int, int]) -> int:
    """The room kept round a cell: the second of `insets` when it covers a square a backdrop covers, else the first."""
    bare, on_backdrop = insets
    return on_backdrop if squares_of(first, last) & backed else bare


def mark_cover(covered: dict, first: tuple[int, int], last: tuple[int, int], what: str, where: str) -> None:
    """Mark the squares of the grid a cell or a backdrop covers; refuse one that a cell of its kind covers already."""
    for row in range(first[0], last[0] + 1):
        for column in range(first[1], last[1] + 1):
            if (row, column) in covered:
                raise PageTypeError(f"{what} and {covered[(row, column)]} both cover row {row + 1}, column {column + 1} "
                                    "— a square of a grid is covered by one cell, and by one backdrop")
            covered[(row, column)] = what.removeprefix(f"{where}: ")


def frame_of(across: list[Rect], down: list[Rect], first: tuple[int, int], last: tuple[int, int]) -> Rect:
    """The rect from the top left of the first square to the bottom right of the last (= the gaps between them included)."""
    left, top = across[first[1]].left, down[first[0]].top
    return Rect(left, top, across[last[1]].right - left, down[last[0]].bottom - top)
