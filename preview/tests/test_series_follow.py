"""When a window moves to the next version of the deck it looks at: the series_follow.js that decides, run in node.

pytest runs it. A list is the decks as `api/decks` gives them: a name, its series, when it was written, its pages.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import pptx_live_preview

NODE = shutil.which("node")
SERIES_FOLLOW = Path(pptx_live_preview.__file__).parent / "assets" / "series_follow.js"
TIMEOUT_S = 20

RUNNER = """
const vm = require('vm');
const fs = require('fs');
const context = vm.createContext({});
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), context);
const deck = (name, modified, extra = {}) => ({ name, series: 'round:w1', modified, slides: 5, error: null, ...extra });
const follow = (before, after, active) => vm.runInContext('followedDeck', context)(before, after, active);
const result = (function () { %s })();
process.stdout.write(JSON.stringify(result));
"""


def run_scenario(body: str):
    """Runs `body` (JavaScript that returns a value) beside series_follow.js and returns what it returned."""
    done = subprocess.run([NODE, "-e", RUNNER % body, str(SERIES_FOLLOW)],
                          capture_output=True, text=True, timeout=TIMEOUT_S, check=True)
    return json.loads(done.stdout)


pytestmark = pytest.mark.skipif(NODE is None, reason="node is needed")


def test_a_window_at_the_newest_version_moves_to_the_next_one():
    assert run_scenario("return follow([deck('w1', 1)], [deck('w1', 1), deck('w2', 2)], 'w1');") == "w2"


def test_a_window_follows_each_round_in_turn():
    assert run_scenario("""
      const w1 = deck('w1', 1), w2 = deck('w2', 2), w3 = deck('w3', 3);
      return [follow([w1], [w1, w2], 'w1'), follow([w1, w2], [w1, w2, w3], 'w2')];
    """) == ["w2", "w3"]


def test_two_versions_that_appear_between_two_readings_take_the_window_to_the_newest():
    assert run_scenario(
        "return follow([deck('w1', 1)], [deck('w1', 1), deck('w2', 2), deck('w3', 3)], 'w1');") == "w3"


def test_a_window_at_an_older_version_stays():
    assert run_scenario("""
      const w1 = deck('w1', 1), w2 = deck('w2', 2), w3 = deck('w3', 3);
      return follow([w1, w2], [w1, w2, w3], 'w1');
    """) is None


def test_the_same_name_written_again_keeps_the_window_where_it_is():
    assert run_scenario("return follow([deck('w3', 3)], [deck('w3', 4)], 'w3');") is None


def test_a_version_not_drawn_yet_is_waited_for():
    assert run_scenario("""
      const w1 = deck('w1', 1), w2 = deck('w2', 2, { slides: 0 });
      return [follow([w1], [w1, w2], 'w1'), follow([w1, w2], [w1, deck('w2', 2)], 'w1')];
    """) == [None, "w2"]


def test_a_version_that_failed_to_draw_is_not_moved_to():
    assert run_scenario(
        "return follow([deck('w1', 1)], [deck('w1', 1), deck('w2', 2, { error: 'x' })], 'w1');") is None


def test_a_deck_of_another_series_is_not_followed():
    assert run_scenario("""
      return follow([deck('w1', 1)], [deck('w1', 1), deck('b', 2, { series: 'round:b' })], 'w1');
    """) is None


def test_a_window_follows_when_the_key_of_its_deck_changed_between_two_readings():
    assert run_scenario("""
      const before = [deck('w1', 1, { series: 'from:a' })];
      return follow(before, [deck('w1', 1, { series: 'from:w1' }), deck('w2', 2, { series: 'from:w1' })], 'w1');
    """) == "w2"


def test_a_deck_with_no_series_stays():
    assert run_scenario("""
      const one = { series: null };
      return follow([deck('a', 1, one)], [deck('a', 1, one), deck('b', 2, one)], 'a');
    """) is None


def test_the_deck_the_window_looked_at_is_gone_and_the_newest_of_its_series_takes_its_place():
    assert run_scenario("return follow([deck('w1', 1)], [deck('w2', 2)], 'w1');") == "w2"


def test_the_first_reading_moves_nothing():
    assert run_scenario("return follow([], [deck('w1', 1), deck('w2', 2)], 'w1');") is None
