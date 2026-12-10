"""Rewriting a manifest's text when a page moves: the page's block changes place, and agenda items with it.
Also what a whole new order comes to in single moves.

`project/commands/move.py` writes what these return; nothing here touches a file.

A page's block is the comments right above its `[[pages]]` line and everything the page says, the tables
under it (`[pages.…]`, `[[pages.…]]`) and the comments right below it included. What stands between two blocks
(blank lines, and a comment set apart from both by a blank line) stays where it is; only the blocks change
places. The block is cut and pasted as text: a TOML library that keeps comments hands the comment above a page
to the page before it, so reordering through one leaves the comment behind.
"""

from __future__ import annotations

import re
import tomllib
from collections.abc import Container, Mapping, Sequence

#: An agenda page's items after a move: per chapter, where each item stood as (chapter, index), and the
#: `highlight_item` that still marks the same one (= `deck/sections.py` works these out)
ItemOrder = tuple[Sequence[Sequence[tuple[int, int]]], "int | None"]

_PAGE, _UNDER, _OTHER = "page", "under", "other"


class ReorderError(ValueError):
    """The pages cannot be moved without changing what the manifest says."""


def reordered(text: str, source: int, target: int) -> str:
    """`text` with the page at `source` moved so that it ends up at `target` (both count from 0)."""
    before = tomllib.loads(text)
    pages = before.get("pages")
    if not isinstance(pages, list) or not pages:
        raise ReorderError("the manifest has no [[pages]]")
    for position in (source, target):
        if not 0 <= position < len(pages):
            raise ReorderError(f"there is no page {position + 1}: the manifest has {len(pages)}")
    if source == target:
        return text

    ended = text.endswith("\n")
    head, blocks, gaps, tail = _split(text if ended else text + "\n")
    if len(blocks) != len(pages):
        raise ReorderError("the pages are not each written as a [[pages]] block, so they cannot be moved")
    blocks.insert(target, blocks.pop(source))
    moved = head + "".join(part for pair in zip(blocks, [*gaps, ""]) for part in pair) + tail
    if not ended:
        moved = moved.removesuffix("\n")

    expected = list(pages)
    expected.insert(target, expected.pop(source))
    if tomllib.loads(moved) != {**before, "pages": expected}:
        raise ReorderError("moving this page would change what the manifest says, not only the order of its pages")
    return moved


def single_moves(order: Sequence[int], anchors: Container[int] = ()) -> list[tuple[int, int]]:
    """The fewest one-page moves, as (source, target) made one after another, that put the pages in `order`.

    `order[i]` is where the page that ends up at `i` stands now. The pages that already stand in the right order
    among themselves stay; where two such sets are of one size, the one with more of `anchors` in it stays.
    """
    staying = _pages_that_stay(order, anchors)
    standing = list(range(len(order)))
    moves = []
    for place, page in enumerate(order):
        if page in staying:
            continue
        source = standing.index(page)
        del standing[source]
        target = standing.index(order[place - 1]) + 1 if place else 0
        standing.insert(target, page)
        if source != target:
            moves.append((source, target))
    return moves


def _pages_that_stay(order: Sequence[int], anchors: Container[int]) -> set[int]:
    """The largest set of pages that rise through `order`, taking the one with the most anchors among the largest."""
    one_page = len(order) + 1  # 1 頁の重み。anchor の分 (+1) を全部足しても 1 頁に届かない
    runs: list[tuple[int, tuple[int, ...]]] = []  # 各位置で終わる一番重い昇順の並び (重み, 頁)
    for page in order:
        weight, pages = max((run for run in runs if run[1][-1] < page), key=lambda run: run[0], default=(0, ()))
        runs.append((weight + one_page + (page in anchors), (*pages, page)))
    return set(max(runs, key=lambda run: run[0], default=(0, ()))[1])


def with_items(text: str, orders: Mapping[int, ItemOrder]) -> str:
    """`text` with the `buckets` of the agenda pages rearranged (= keyed by the page's position, from 0).

    A page that does not write its own `buckets` (= a recipe's) is left alone.
    """
    if not orders:
        return text
    try:
        import tomlkit  # only a move that changes an agenda needs it
    except ImportError as error:  # an environment made before the toolkit asked for it
        raise ReorderError("moving this page changes an agenda, and this install has no tomlkit — "
                           "install the toolkit again, then move the page") from error

    document = tomlkit.parse(text)
    expected = tomllib.loads(text)
    for position, (chapters, highlight_item) in orders.items():
        said = expected["pages"][position]
        if "buckets" not in said:
            continue
        page = document["pages"][position]
        _rearrange([chapter[1] for chapter in page["buckets"]], chapters)
        before = [list(chapter[1]) for chapter in said["buckets"]]
        for chapter, refs in zip(said["buckets"], chapters):
            chapter[1] = [before[number][index] for number, index in refs]
        if highlight_item is not None and "highlight_item" in said:
            page["highlight_item"] = said["highlight_item"] = highlight_item
    rewritten = tomlkit.dumps(document)
    if tomllib.loads(rewritten) != expected:
        raise ReorderError("the agenda's items could not be moved without changing something else")
    return rewritten


def _rearrange(arrays: list, chapters: Sequence[Sequence[tuple[int, int]]]) -> None:
    """Give each chapter's array its new items, moving what was written so each keeps the way it was written."""
    written = {(number, index): item for number, array in enumerate(arrays) for index, item in enumerate(array)}
    for number, (array, refs) in enumerate(zip(arrays, chapters)):
        standing = [(number, index) for index in range(len(array))]
        for index in reversed(range(len(standing))):
            if standing[index] not in refs:
                del array[index]
                del standing[index]
        staying = [ref for ref in refs if ref in standing]
        for index, ref in enumerate(staying):
            if standing[index] != ref:
                array[index] = written[ref]
        for index, ref in enumerate(refs):
            if ref not in staying:
                _insert(array, index, written[ref])


def _insert(array, index: int, item: object) -> None:
    """Put an item into a tomlkit array, with the space after its comma on a one-line array too."""
    if index == 0 and len(array) and "\n" not in array.as_string():
        # tomlkit writes no space after an item put first on one line: put the old first second, then replace it
        array.insert(1, array[0])
        array[0] = item
    else:
        array.insert(index, item)


def _split(text: str) -> tuple[str, list[str], list[str], str]:
    """The text as (what is before the pages, each page's block, what stands between blocks, what follows)."""
    lines = re.findall(r"[^\n]*\n", text)
    headers = _headers(lines)
    starts = [index for index, kind in headers if kind == _PAGE]
    if not starts:
        return text, [], [], ""

    spans: list[tuple[int, int]] = []
    floor = 0  # 前の頁の中身の終わり (= ここより上の注釈は取らない)
    for number, start in enumerate(starts):
        last = number == len(starts) - 1
        limit = next((index for index, kind in headers if index > start and kind != _UNDER), len(lines))
        if not last and limit != starts[number + 1]:
            raise ReorderError("a table that is not a page stands between the pages, so they cannot be moved")
        said = limit
        while said > start + 1 and (not lines[said - 1].strip() or _is_comment(lines[said - 1])):
            said -= 1
        opened = start
        while opened > floor and _is_comment(lines[opened - 1]):
            opened -= 1
        # 中身の下に続く注釈は、空行までがこの頁の物。空行が無ければ、次の頁の「直前の注釈」
        end = next((index for index in range(said, limit) if not lines[index].strip()), limit if last else said)
        spans.append((opened, end))
        floor = said

    blocks = ["".join(lines[opened:end]) for opened, end in spans]
    gaps = ["".join(lines[before[1]:after[0]]) for before, after in zip(spans, spans[1:])]
    return "".join(lines[:spans[0][0]]), blocks, gaps, "".join(lines[spans[-1][1]:])


def _is_comment(line: str) -> bool:
    return line.lstrip().startswith("#")


def _headers(lines: list[str]) -> list[tuple[int, str]]:
    """Every table header of the text as (its line, whether it opens a page, sits under one, or is neither).

    A line that looks like a header can be a row of an array or a line of a long string. It is a header only
    when what stands between the header before it and this line reads as TOML by itself.
    """
    found: list[tuple[int, str]] = []
    opened = 0
    for index, line in enumerate(lines):
        if not line.lstrip().startswith("["):
            continue
        try:
            table = tomllib.loads(line.strip())
            tomllib.loads("".join(lines[opened:index]))
        except tomllib.TOMLDecodeError:
            continue
        name, value = next(iter(table.items()))
        kind = _OTHER if name != "pages" else _PAGE if value == [{}] else _UNDER
        found.append((index, kind))
        opened = index
    return found
