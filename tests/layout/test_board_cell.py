"""A `board` in a compose cell is its table: drawn like a `table` cell, and refused the keys a cell does not read.

見張るのは 1 つ ― マスに入れた `board` が、何も描かずに通らず、`table` のマスと同じ表を、同じ高さ (= 字の分) で描くこと。
"""

from __future__ import annotations

#: written when a page of words in boxes alone could be built (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True


import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import build  # noqa: E402

from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402

TABLE = [["Item", "State"], ["Design", "done"], ["Trial", "going"]]


def compose(*cells):
    return build({"type": "compose", "title": "A page", "rows": [{"cells": list(cells)}]})


def tables(page):
    return [e for e in page.build() if e.kind == "table"]


class ABoardInACellIsItsTable(unittest.TestCase):
    def test_it_draws_the_table_it_holds(self):
        (table,) = tables(compose({"text": "beside"}, {"board": {"table": TABLE}}))
        self.assertGreater(table.rect.height, 0)

    def test_it_is_drawn_as_the_same_table_a_table_cell_draws(self):
        (as_board,) = tables(compose({"text": "beside"}, {"board": {"table": TABLE}}))
        (as_table,) = tables(compose({"text": "beside"}, {"table": TABLE}))
        self.assertEqual(as_table.rect, as_board.rect)

    def test_a_key_the_cell_does_not_read_is_refused(self):
        with self.assertRaises(PageTypeError) as stopped:
            compose({"board": {"table": TABLE, "note": "x"}})
        self.assertIn("does not take note", str(stopped.exception))

    def test_a_board_without_its_table_is_refused(self):
        with self.assertRaises(PageTypeError) as stopped:
            compose({"board": {}})
        self.assertIn("`table`", str(stopped.exception))


if __name__ == "__main__":
    unittest.main()
