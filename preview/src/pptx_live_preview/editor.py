"""What the preview asks of whatever built a deck, so that its pages can be reordered.

The caller of `serve` hands one in; the preview imports none.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol


class Editor(Protocol):
    """Reorders the pages of the decks it knows how to build."""

    def editable(self, pptx: Path) -> bool:
        """Whether what built this deck is found and its pages can be reordered."""

    def reorder(self, pptx: Path, order: Sequence[int]) -> None:
        """Put the pages in a new order and build the deck again.

        `order[i]` is where the page that ends up at `i` stands now, counted from 0. Returns once the .pptx has
        been written. Raises `ValueError`, with a reason of one to three lines to show on the page, when the
        order cannot be made, one that does not name each page once among them; nothing is changed then.
        """
