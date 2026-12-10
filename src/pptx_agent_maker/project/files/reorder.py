"""Moving one page of a manifest's text to another place, leaving every other character as it was.

`project/commands/move.py` writes what this returns; nothing here touches a file.

A page's block is the comments right above its `[[pages]]` line and everything the page says, the tables
under it (`[pages.…]`, `[[pages.…]]`) and the comments right below it included. What stands between two blocks
(blank lines, and a comment set apart from both by a blank line) stays where it is; only the blocks change
places. The block is cut and pasted as text: a TOML library that keeps comments hands the comment above a page
to the page before it, so reordering through one leaves the comment behind.
"""

from __future__ import annotations

import re
import tomllib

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
