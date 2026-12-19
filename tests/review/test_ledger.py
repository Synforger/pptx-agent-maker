"""Tests for the ledger of what the toolkit last wrote: a deck is matched by name in one Unicode form."""

from __future__ import annotations

import json
import subprocess
import sys
import unicodedata
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import fcntl

from pptx_agent_maker.project.files.state_folder import STATE
from pptx_agent_maker.review.ledger import LEDGER, LEDGER_LOCK, remember, touched_by_hand

#: A deck name with voiced kana, so its composed (NFC) and decomposed (NFD) forms differ.
TYPED = "\u8cc7\u6599\u30c7\u30c3\u30ad.pptx"
DECOMPOSED = unicodedata.normalize("NFD", TYPED)


class LedgerNameTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.assertNotEqual(TYPED, DECOMPOSED)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_an_entry_written_under_the_decomposed_name_is_found_by_the_typed_one(self) -> None:
        deck = self.folder / TYPED
        deck.write_bytes(b"built")
        remember(deck)
        ledger = self.folder / STATE / LEDGER
        known = json.loads(ledger.read_text())
        ledger.write_text(json.dumps({DECOMPOSED: known[TYPED]}), encoding="utf-8")
        self.assertFalse(touched_by_hand(deck))

    def test_the_ledger_keys_a_deck_by_its_composed_name(self) -> None:
        deck = self.folder / DECOMPOSED
        deck.write_bytes(b"built")
        remember(deck)
        known = json.loads((self.folder / STATE / LEDGER).read_text())
        self.assertEqual(list(known), [TYPED])

    def test_a_deck_changed_after_the_build_is_still_seen_as_touched(self) -> None:
        deck = self.folder / TYPED
        deck.write_bytes(b"built")
        remember(deck)
        deck.write_bytes(b"edited by hand")
        self.assertTrue(touched_by_hand(deck))


if __name__ == "__main__":
    unittest.main()


#: How many times each of the two builds records its deck (= enough for their reads and writes to cross)
ROUNDS = 200
#: One build: write the deck anew and record it, again and again, as `build` does at its end
BUILD = """
import sys
from pathlib import Path
from pptx_agent_maker.review.ledger import remember
deck = Path(sys.argv[1])
for round in range(int(sys.argv[2])):
    deck.write_bytes(f"{deck.name} {round}".encode())
    remember(deck)
"""


class LedgerAtOnceTest(unittest.TestCase):
    """Two builds in one workspace at once: each deck stays the toolkit's own for the next build."""

    def test_two_builds_at_once_leave_both_decks_recorded_as_built(self) -> None:
        with TemporaryDirectory() as tmp:
            decks = [Path(tmp) / "main.pptx", Path(tmp) / "trial.pptx"]
            builds = [subprocess.Popen([sys.executable, "-c", BUILD, str(deck), str(ROUNDS)]) for deck in decks]
            self.assertEqual([0, 0], [build.wait(timeout=120) for build in builds])
            for deck in decks:
                self.assertFalse(touched_by_hand(deck), deck.name)

#: One build that says when it is about to record its deck, then records it
RECORDER = """
import sys
from pathlib import Path
from pptx_agent_maker.review.ledger import remember
print("recording", flush=True)
remember(Path(sys.argv[1]))
"""
#: How long a build that waits for the ledger is watched to see it does not go on
HELD_SECONDS = 1.0


class LedgerHeldTest(unittest.TestCase):
    """A build waits for the ledger while another build holds it, and goes on once it is let go."""

    def test_a_build_does_not_write_the_ledger_while_another_holds_it(self) -> None:
        with TemporaryDirectory() as tmp:
            deck = Path(tmp) / "deck.pptx"
            deck.write_bytes(b"built")
            state = Path(tmp) / STATE
            state.mkdir()
            with open(state / LEDGER_LOCK, "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                build = subprocess.Popen([sys.executable, "-c", RECORDER, str(deck)], stdout=subprocess.PIPE,
                                         text=True)
                self.assertEqual("recording", build.stdout.readline().strip())
                with self.assertRaises(subprocess.TimeoutExpired):
                    build.wait(timeout=HELD_SECONDS)
                self.assertFalse((state / LEDGER).exists())
            self.assertEqual(0, build.wait(timeout=60))
            self.assertFalse(touched_by_hand(deck))
