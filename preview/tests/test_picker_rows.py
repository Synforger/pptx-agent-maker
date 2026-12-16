"""The rows of the deck picker while the list lacks the deck the window is on.

pytest runs it: the picker_rows.js that decides, run in node.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import pptx_live_preview

NODE = shutil.which("node")
PICKER_ROWS = Path(pptx_live_preview.__file__).parent / "assets" / "picker_rows.js"
TIMEOUT_S = 20

RUNNER = """
const vm = require('vm');
const fs = require('fs');
const context = vm.createContext({});
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), context);
const seenDeck = (...args) => vm.runInContext('seenDeck', context)(...args);
const pickerRows = (...args) => vm.runInContext('pickerRows', context)(...args);
const decks = (...names) => names.map((name) => ({ name, title: name.toUpperCase() }));
const shown = (rows) => rows.map((row) => row.deck.name + (row.rebuilding ? '*' : ''));
const result = (function () { %s })();
process.stdout.write(JSON.stringify(result));
"""

pytestmark = pytest.mark.skipif(NODE is None, reason="node is needed")


def run_scenario(body: str):
    """Runs `body` (JavaScript that returns a value) beside picker_rows.js and returns what it returned."""
    done = subprocess.run([NODE, "-e", RUNNER % body, str(PICKER_ROWS)],
                          capture_output=True, text=True, timeout=TIMEOUT_S, check=True)
    return json.loads(done.stdout)


def test_a_deck_in_the_list_is_one_of_its_rows_and_nothing_is_marked():
    assert run_scenario("""
      const list = decks('a', 'b', 'c');
      return shown(pickerRows(list, 'b', seenDeck(list, 'b', null)));""") == ["a", "b", "c"]


def test_a_deck_the_list_lacks_keeps_its_place_in_the_rows_marked_as_rebuilding():
    assert run_scenario("""
      const before = decks('a', 'b', 'c');
      const seen = seenDeck(before, 'b', null);
      const after = decks('a', 'c');
      return [shown(pickerRows(after, 'b', seenDeck(after, 'b', seen))),
              seenDeck(after, 'b', seen).deck.title];""") == [["a", "b*", "c"], "B"]


def test_a_deck_at_either_end_of_the_list_stays_at_that_end():
    assert run_scenario("""
      const before = decks('a', 'b', 'c');
      const after = decks('b');
      return ['a', 'c'].map((name) => shown(pickerRows(after, name, seenDeck(after, name, seenDeck(before, name, null)))));""") \
        == [["a*", "b"], ["b", "c*"]]


def test_the_place_is_kept_over_several_readings_of_a_list_that_lacks_the_deck():
    assert run_scenario("""
      let seen = seenDeck(decks('a', 'b', 'c'), 'b', null);
      for (const list of [decks('a', 'c'), decks('c'), decks()]) seen = seenDeck(list, 'b', seen);
      return [shown(pickerRows(decks('a', 'c'), 'b', seen)), shown(pickerRows(decks(), 'b', seen))];""") \
        == [["a", "b*", "c"], ["b*"]]


def test_the_place_is_the_one_of_the_last_reading_that_had_the_deck():
    assert run_scenario("""
      let seen = seenDeck(decks('a', 'b', 'c'), 'c', null);
      seen = seenDeck(decks('a', 'c'), 'c', seen);
      seen = seenDeck(decks('a'), 'c', seen);
      return shown(pickerRows(decks('a', 'z'), 'c', seen));""") == ["a", "c*", "z"]


def test_a_deck_the_list_never_had_is_a_row_at_the_end_named_by_its_file():
    assert run_scenario("""
      const list = decks('a', 'b');
      const seen = seenDeck(list, 'x', null);
      return [shown(pickerRows(list, 'x', seen)), seen.deck];""") == [["a", "b", "x*"], {"name": "x"}]


def test_a_window_with_no_deck_has_no_row_of_its_own():
    assert run_scenario("""
      const list = decks('a', 'b');
      return [seenDeck(list, null, null), shown(pickerRows(list, null, null)), shown(pickerRows([], null, null))];""") \
        == [None, ["a", "b"], []]


def test_a_deck_the_window_moved_to_is_not_taken_for_the_one_it_left():
    assert run_scenario("""
      let seen = seenDeck(decks('a', 'b', 'c'), 'a', null);
      seen = seenDeck(decks('b', 'c'), 'b', seen);
      return [seen.index, shown(pickerRows(decks('b', 'c'), 'b', seen))];""") == [0, ["b", "c"]]
