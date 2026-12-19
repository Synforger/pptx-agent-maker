"""The preview takes its port before the first drawing of its decks ends (= the page answers at once)."""

from __future__ import annotations

import socket
import threading
from pathlib import Path

from pptx_live_preview import __main__ as entry

#: How long the test waits for the first drawing to begin before it gives up
WAIT_SECONDS = 10.0


class SlowDecks:
    """A deck set whose first drawing does not end until the test lets it, as a large deck on a busy machine."""

    def __init__(self) -> None:
        self.source = Path("decks")
        self.begun = threading.Event()
        self.let_go = threading.Event()
        self.closed = threading.Event()

    def rescan_and_rerender(self, force: bool = False, rebuild: bool = False) -> None:
        self.begun.set()
        self.let_go.wait()

    def deck_names(self) -> list[str]:
        return []

    def deck(self, name: str):
        return None


def test_the_port_answers_while_the_first_drawing_still_runs() -> None:
    decks = SlowDecks()
    server = entry.start(decks, 0)
    try:
        assert decks.begun.wait(WAIT_SECONDS)
        assert not decks.let_go.is_set()
        host, port = server.server_address
        with socket.create_connection((host, port), timeout=WAIT_SECONDS):
            pass
    finally:
        decks.let_go.set()
        decks.closed.set()  # the watch that follows the first drawing ends with the set
        server.server_close()
