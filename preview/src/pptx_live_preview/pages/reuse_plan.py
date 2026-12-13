"""Which pages of a deck can keep the picture they had, and which have to be drawn."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class ReusePlan:
    """For each position of a deck: the picture it keeps, or that it is drawn again."""

    kept: Mapping[int, str]  # position -> the hash of the picture the page keeps
    drawn: tuple[int, ...]  # the positions that are drawn, in reading order


def plan_reuse(keys: Sequence[str | None], had_keys: Sequence[str | None], had_pictures: Sequence[str],
               has_picture: Callable[[str], bool]) -> ReusePlan:
    """Keep the picture of every page whose key is one the deck had before, and draw the others.

    `had_keys` and `had_pictures` are the keys and the picture hashes of the deck as it was last drawn, page by page,
    and `has_picture` says whether a picture is still in the store. A page that has no key is always drawn.
    """
    known: dict[str, str] = {}
    if len(had_keys) == len(had_pictures):
        for key, picture in zip(had_keys, had_pictures):
            if key is not None and has_picture(picture):
                known.setdefault(key, picture)
    kept = {position: known[key] for position, key in enumerate(keys) if key is not None and key in known}
    return ReusePlan(kept=kept, drawn=tuple(position for position in range(len(keys)) if position not in kept))
