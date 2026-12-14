"""What the page calls a deck: the title of its first page, else its file name; the window's title built from it.

pytest runs it: the deck_label.js that decides, run in node.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import pptx_live_preview

NODE = shutil.which("node")
DECK_LABEL = Path(pptx_live_preview.__file__).parent / "assets" / "deck_label.js"
TIMEOUT_S = 20

RUNNER = """
const vm = require('vm');
const fs = require('fs');
const context = vm.createContext({});
vm.runInContext(fs.readFileSync(process.argv[1], 'utf8'), context);
const label = (deck) => vm.runInContext('deckLabel', context)(deck);
const title = (deck, project, projectTitle) => vm.runInContext('windowTitle', context)(deck, project, projectTitle);
const result = (function () { %s })();
process.stdout.write(JSON.stringify(result));
"""


def run_scenario(body: str):
    """Runs `body` (JavaScript that returns a value) beside deck_label.js and returns what it returned."""
    done = subprocess.run([NODE, "-e", RUNNER % body, str(DECK_LABEL)],
                          capture_output=True, text=True, timeout=TIMEOUT_S, check=True)
    return json.loads(done.stdout)


pytestmark = pytest.mark.skipif(NODE is None, reason="node is needed")


def test_a_deck_is_called_by_the_title_of_its_first_page():
    assert run_scenario("return label({ name: 'cover_report', title: '四半期の報告' });") == "四半期の報告"


def test_a_deck_with_no_title_is_called_by_its_file_name():
    assert run_scenario("return [label({ name: 'w1', title: '' }), label({ name: 'w1' })];") == ["w1", "w1"]


def test_the_window_is_titled_by_the_deck_and_the_preview():
    assert run_scenario("return title({ name: 'cover_report', title: '四半期の報告' }, null, 'folder');") \
        == "四半期の報告 · pptx-live-preview"


def test_the_window_of_decks_of_several_projects_is_titled_by_the_deck_and_the_project():
    assert run_scenario("return title({ name: 'a', title: '四半期の報告' }, 'alpha', 'Alpha');") == "四半期の報告 · Alpha"


def test_a_deck_with_no_title_leaves_the_window_titled_as_before():
    assert run_scenario("return [title({ name: 'w1', title: '' }, null, 'folder'), title(undefined, null, '')];") \
        == ["folder · pptx-live-preview", None]
