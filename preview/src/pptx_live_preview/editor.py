"""What the preview asks of whatever built a deck, so that its pages can be reordered and its versions found.

The caller of `serve` hands one in; the preview imports none.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol


class Editor(Protocol):
    """Reorders the pages of the decks it knows how to build, and says which decks are versions of one deck."""

    def series(self, pptx: Path) -> str | None:
        """A key that the versions of one deck share (a deck of the next round has the key of the round before).

        None when it does not know where this deck came from; the preview then reads the deck's own cover and chapters.
        """

    def editable(self, pptx: Path) -> bool:
        """Whether what built this deck is found and its pages can be reordered."""

    def move(self, pptx: Path, moves: Sequence[tuple[int, int]]) -> None:
        """Move pages, one move after another, and build the deck again, once.

        Each move is (source, target): the page at `source` goes so that it stands at `target`, positions
        counted from 0 as the moves before it have left them. Returns once the .pptx has been written. Raises
        `ValueError`, with a reason of one to three lines to show on the page, when the moves cannot be made;
        nothing is changed then.
        """
