"""The legend of a bar, column, line, stacked or waterfall chart: shown with a second series, and the page may say otherwise.

見張るのは 1 つ ― `legend = false` でグラフの凡例を消せること (= 同じ系列の 2 つのグラフを並べる頁が、凡例を 1 つにするため)。
`legend = true` は系列が 1 つでも出し、真偽でない値は止まる。書かなければ今までどおり、系列が 2 つ以上の時だけ出る。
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

TWO = {"kind": "stacked", "y": "count", "categories": ["A", "B"],
       "series": [{"name": "north", "values": [3, 5]}, {"name": "south", "values": [2, 4]}]}
ONE = {"kind": "column", "y": "count", "categories": ["A", "B"], "series": [{"name": "north", "values": [3, 5]}]}


def legends(*charts):
    """Whether each chart of a page of side-by-side charts carries a legend."""
    page = build({"type": "compose", "title": "A page", "rows": [{"cells": [{"chart": chart} for chart in charts]}]})
    return [e.legend for e in page.build() if e.kind == "chart"]


class TheLegendOfAChart(unittest.TestCase):
    def test_unsaid_it_comes_with_a_second_series(self):
        self.assertEqual([True, False], legends(TWO, ONE))

    def test_false_takes_it_off_one_of_two_charts_that_name_the_same_series(self):
        self.assertEqual([True, False], legends(TWO, {**TWO, "legend": False}))

    def test_true_puts_it_on_a_chart_of_one_series(self):
        self.assertEqual([True], legends({**ONE, "legend": True}))

    def test_it_is_true_or_false_and_nothing_else(self):
        for said in ("no", 0, ["a"]):
            with self.subTest(said=said), self.assertRaises(PageTypeError) as stopped:
                legends({**TWO, "legend": said})
            self.assertIn("`legend` is true or false", str(stopped.exception))

    def test_a_waterfall_takes_it_too(self):
        waterfall = {"kind": "waterfall", "y": "profit", "categories": ["a", "b", "c"],
                     "series": [{"name": "profit", "values": [10, 5, 15]}], "totals": ["a", "c"]}
        self.assertEqual([True], legends({**waterfall, "legend": True}))


if __name__ == "__main__":
    unittest.main()
