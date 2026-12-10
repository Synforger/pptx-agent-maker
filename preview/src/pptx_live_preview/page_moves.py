"""Reorder the pages of a deck through the editor and draw the deck again, one new order of a deck at a time.

`server` holds one when the preview was started with an editor.
"""

from __future__ import annotations

import threading
from collections.abc import Sequence
from pathlib import Path

from .editor import Editor
from .state import DeckSet, DeckState


class PageMoves:
    """The page moves of the decks behind one preview.

    A move is running from the request until the deck it rewrote has been drawn. The positions of a new order
    are read off the drawn list, so a second one of the same deck is not taken before that.
    """

    def __init__(self, editor: Editor) -> None:
        self.editor = editor
        self._lock = threading.Lock()
        self._running: set[Path] = set()

    def is_editable(self, deck: DeckState) -> bool:
        """Whether the pages of `deck` can be moved (= never those of an album, which nothing builds)."""
        return not deck.is_album and self.editor.editable(deck.pptx)

    def is_running(self, deck: DeckState) -> bool:
        with self._lock:
            return deck.pptx in self._running

    def reorder(self, decks: DeckSet, deck: DeckState, order: Sequence[int]) -> bool:
        """Put the pages in a new order, then draw the deck again behind the answer.

        Returns True once the editor has written the deck, and False, having moved nothing, while an earlier
        move of the deck is running. Raises what the editor raises.
        """
        with self._lock:
            if deck.pptx in self._running:
                return False
            self._running.add(deck.pptx)
        decks.announce()
        try:
            self.editor.reorder(deck.pptx, order)
        except BaseException:
            self._end(decks, deck)
            raise
        threading.Thread(target=self._draw, args=(decks, deck), daemon=True).start()
        return True

    def _draw(self, decks: DeckSet, deck: DeckState) -> None:
        try:
            decks.redraw(deck)
        finally:
            self._end(decks, deck)

    def _end(self, decks: DeckSet, deck: DeckState) -> None:
        with self._lock:
            self._running.discard(deck.pptx)
        decks.announce()
