"""What a preview window looks at stays its own: the window_view.js that keeps it, run in node.

pytest runs it. Two windows are two storages of their own over one shared storage, as two browser windows are.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import pptx_live_preview

NODE = shutil.which("node")
WINDOW_VIEW = Path(pptx_live_preview.__file__).parent / "assets" / "window_view.js"
TIMEOUT_S = 20

# Runs the file in a bare context, then the scenario below it, and prints what the scenario returns as JSON.
RUNNER = """
const vm = require('vm');
const fs = require('fs');
const code = fs.readFileSync(process.argv[1], 'utf8');
const context = vm.createContext({});
vm.runInContext(code, context);
const store = () => { const m = new Map(); return {
  getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => { m.set(k, String(v)); } }; };
const open = (own, shared, place) => vm.runInContext('createWindowView', context)(own, shared, place);
const result = (function () { %s })();
process.stdout.write(JSON.stringify(result));
"""


def run_scenario(body: str) -> dict:
    """Runs `body` (JavaScript that returns a value) beside window_view.js and returns what it returned."""
    done = subprocess.run(
        [NODE, "-e", RUNNER % body, str(WINDOW_VIEW)],
        capture_output=True,
        text=True,
        timeout=TIMEOUT_S,
        check=True,
    )
    return json.loads(done.stdout)


pytestmark = pytest.mark.skipif(NODE is None, reason="node is needed")


def test_a_window_is_not_moved_by_what_another_window_chooses_later():
    seen = run_scenario("""
      const shared = store(), a = open(store(), shared), b = open(store(), shared);
      b.setProject('alpha'); b.setDeck('alpha', 'talk'); b.setPage('alpha', 'talk', 3);
      b.opened('alpha', 'talk');                       // B reads the outline once, and keeps what it read
      a.setProject('beta'); a.setDeck('beta', 'other'); a.setPage('beta', 'other', 5);
      a.setOpened('alpha', 'talk', ['x', 'y']);        // A opens nodes of the same deck and writes it to the shared place
      return { project: b.project(), deck: b.deck('alpha'), page: b.page('alpha', 'talk'),
               opened: [...b.opened('alpha', 'talk')] };
    """)
    assert seen == {"project": "alpha", "deck": "talk", "page": 3, "opened": []}


def test_a_new_window_starts_from_the_outline_the_last_window_left():
    seen = run_scenario("""
      const shared = store(), a = open(store(), shared), c = open(store(), shared);
      a.setOpened('alpha', 'talk', ['x', 'y']);
      return { project: c.project(), deck: c.deck('alpha'), page: c.page('alpha', 'talk'),
               opened: [...c.opened('alpha', 'talk')] };
    """)
    assert seen == {"project": None, "deck": None, "page": None, "opened": ["x", "y"]}


def test_a_window_keeps_a_deck_and_a_page_for_each_project():
    seen = run_scenario("""
      const w = open(store(), store());
      w.setDeck('alpha', 'talk'); w.setDeck('beta', 'other');
      w.setPage('alpha', 'talk', 2); w.setPage('alpha', 'second', 4);
      return { alpha: w.deck('alpha'), beta: w.deck('beta'), talk: w.page('alpha', 'talk'),
               second: w.page('alpha', 'second'), none: w.page('beta', 'other') };
    """)
    assert seen == {"alpha": "talk", "beta": "other", "talk": 2, "second": 4, "none": None}


def test_a_window_whose_storage_cannot_be_written_still_answers():
    seen = run_scenario("""
      const broken = { getItem: () => { throw new Error('no'); }, setItem: () => { throw new Error('no'); } };
      const w = open(broken, broken);
      w.setProject('alpha'); w.setPage('alpha', 'talk', 2); w.setOpened('alpha', 'talk', ['x']);
      return { project: w.project(), page: w.page('alpha', 'talk'), opened: [...w.opened('alpha', 'talk')] };
    """)
    assert seen == {"project": None, "page": None, "opened": []}


def test_a_window_made_again_at_its_address_comes_back_to_what_it_looked_at():
    seen = run_scenario("""
      const shared = store();
      const first = open(store(), shared, '/?only=m');
      first.setProject('m'); first.setDeck('m', 'report'); first.setPage('m', 'report', 4);
      const other = open(store(), shared, '/');        // another window, at another address, chooses later
      other.setProject('s'); other.setDeck('m', 'kickoff'); other.setPage('m', 'kickoff', 2);
      const again = open(store(), shared, '/?only=m');  // the app was started again: the window's own storage is gone
      return { project: again.project(), deck: again.deck('m'), page: again.page('m', 'report') };
    """)
    assert seen == {"project": "m", "deck": "report", "page": 4}


def test_a_new_window_at_another_address_does_not_take_what_this_address_looked_at():
    seen = run_scenario("""
      const shared = store();
      open(store(), shared, '/?only=m').setDeck('m', 'report');
      const elsewhere = open(store(), shared, '/?only=s');
      return { deck: elsewhere.deck('m') };
    """)
    assert seen == {"deck": None}


def test_frames_at_other_addresses_in_one_page_do_not_read_each_others_choice():
    seen = run_scenario("""
      const page = store(), shared = store();          // one page of the client holds both frames: one session storage
      const report = open(page, shared, '/?only=m');
      report.setDeck('m', 'report'); report.setPage('m', 'report', 7);
      const other = open(page, shared, '/');           // the frame of another tab looks at another deck of the project
      other.setDeck('m', 'thin');
      const again = open(page, shared, '/?only=m');    // the report's frame is made again in the same page
      return { deck: again.deck('m'), page: again.page('m', 'report') };
    """)
    assert seen == {"deck": "report", "page": 7}


def test_a_window_keeps_its_page_list_folded_and_a_new_window_starts_as_the_last_one_left_it():
    seen = run_scenario("""
      const shared = store(), a = open(store(), shared);
      const before = a.stripHidden();
      a.setStripHidden(true);
      const b = open(store(), shared);                 // a new window at the same address
      const started = b.stripHidden();
      b.setStripHidden(false);                         // B shows its list again: A keeps its own
      return { before, folded: a.stripHidden(), started, b: b.stripHidden(), a: a.stripHidden() };
    """)
    assert seen == {"before": False, "folded": True, "started": True, "b": False, "a": True}
