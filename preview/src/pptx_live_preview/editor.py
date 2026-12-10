"""What the preview asks of whatever built a deck, so that its pages can be reordered.

The caller of `serve` hands one in; the preview imports none.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol


class Editor(Protocol):
    """Reorders the pages of the decks it knows how to build."""

    def editable(self, pptx: Path) -> bool:
        """Whether what built this deck is found and its pages can be reordered."""

    def move(self, pptx: Path, source: int, target: int) -> None:
        """Move the page at `source` so that it stands at `target`, and build the deck again.

        Positions count from 0. Returns once the .pptx has been written. Raises `ValueError`, with a reason
        of one to three lines to show on the page, when the move cannot be made; nothing is changed then.
        """
