"""Lay the pages a person asked to change against the pages that changed.

`pptx-agent-maker compare --asked` calls this with the pages named on the command line and the `PageDifference`s of the
two decks; touches no file.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from .._common.page_label import page_number
from .page_difference import PageDifference

_RANGE = re.compile(r"(\d+)(?:-(\d+))?")


@dataclass(frozen=True)
class AskedPages:
    """The pages of a comparison, by whether they were asked for and whether they changed (= places in the file, from 1).

    ``is_length_changed`` は前後で頁の数が違う時 True (= 足し引きした頁の後ろは、隣の頁と比べている)。
    """

    changed_as_asked: tuple[int, ...]
    asked_but_unchanged: tuple[int, ...]
    changed_unasked: tuple[int, ...]
    is_length_changed: bool

    @property
    def is_met(self) -> bool:
        """Every page asked for changed, and no other page did."""
        return not self.asked_but_unchanged and not self.changed_unasked


def parse_page_numbers(text: str) -> tuple[int, ...]:
    """The numbers a list like `3,5-7` names, smallest first.

    ⚠ **読めない書き方は止める。**黙って飛ばすと、頼まれた頁が「頼まれていない」側に数えられる。
    """
    numbers: set[int] = set()
    for piece in text.split(","):
        found = _RANGE.fullmatch(piece.strip())
        if found is None:
            raise ValueError(f"cannot read {piece.strip()!r} as a page: write the numbers printed on the pages, like 3,5-7")
        first = int(found[1])
        last = int(found[2] or first)
        if last < first:
            raise ValueError(f"the range {piece.strip()} runs backwards")
        numbers.update(range(first, last + 1))
    return tuple(sorted(numbers))


def sort_by_asked(differences: list[PageDifference], printed: Iterable[int], first_number: int = 1) -> AskedPages:
    """Sort the pages of a comparison by the numbers a person asked for (= the numbers printed on the pages).

    ⚠ **どちらの資料にも無い番号は止める。**数え始めが 0 の資料で位置と取り違えた番号が、黙って別の頁を指す。
    """
    places = {number - first_number + 1 for number in printed}
    known = {difference.number for difference in differences}
    if missing := sorted(places - known):
        last_number = first_number + len(differences) - 1
        named = ", ".join(str(place + first_number - 1) for place in missing)
        raise ValueError(f"neither deck has a page {named}: the printed numbers run from {first_number} to {last_number}")
    changed = {difference.number for difference in differences if difference.is_changed}
    return AskedPages(
        changed_as_asked=tuple(sorted(places & changed)),
        asked_but_unchanged=tuple(sorted(places - changed)),
        changed_unasked=tuple(sorted(changed - places)),
        is_length_changed=any(difference.before_size is None or difference.after_size is None
                              for difference in differences),
    )


def render_asked(asked: AskedPages, first_number: int = 1) -> str:
    """The lines `compare --asked` adds under the report of the pages."""
    def named(places: tuple[int, ...]) -> str:
        return ", ".join(page_number(place, first_number) for place in places) or "none"

    lines = [f"asked for and changed: {named(asked.changed_as_asked)}",
             f"asked for but not changed: {named(asked.asked_but_unchanged)}",
             f"changed without being asked for: {named(asked.changed_unasked)}"]
    if asked.is_length_changed:
        lines.append("note: the decks do not have the same number of pages, so every page after an added or a removed one "
                     "is laid over its neighbour. Add or remove pages in a build of its own, and compare the two builds apart")
    return "\n".join(lines)
