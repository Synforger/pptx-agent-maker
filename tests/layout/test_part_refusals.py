"""What a refusal says when a part is put where it cannot stand: where it can stand instead.

見張るのは 1 つ ― 箱 (= カード・ノード)・表のセル・グラフ・線表の棒に別の部品を書いて止まった時と、1 つのマスに部品を 2 つ書いて
止まった時に、文が置ける所 (= 隣のマス・`rows`・`panel`・格子) を言うこと (= 「持たない」だけで終わると、組めないと読まれる)。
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

CHART = {"kind": "column", "y": "count", "categories": ["A"], "series": [{"name": "count", "values": [3]}]}


def compose(cell):
    return build({"type": "compose", "title": "A page", "rows": [{"cells": [cell]}]})


class ARefusalSaysWhereThePartCanStand(unittest.TestCase):
    """The words after what is refused: the places that do take it."""

    def refused(self, cell, *places):
        with self.assertRaises(PageTypeError) as stopped:
            compose(cell)
        for place in places:
            self.assertIn(place, str(stopped.exception))

    def test_a_chart_in_a_card_points_to_the_cell_beside_it_and_to_a_panel(self):
        self.refused({"card": {"heading": "A", "chart": CHART}}, "does not take chart", "cell beside it", "`panel`")

    def test_a_picture_in_a_flow_node_points_to_the_same_places(self):
        node = {"heading": "A", "figure": "dot.png"}
        self.refused({"flow": {"stages": [{"name": "S", "nodes": [node]}, {"name": "T", "nodes": [["B", "b"]]}]}},
                     "does not take figure", "cell beside it", "`panel`")

    def test_a_chart_in_a_table_cell_points_to_a_bare_chart(self):
        self.refused({"table": [["h", "v"], ["a", {"chart": CHART}]], "table_columns": [1, 1]},
                     "a chart in a table cell is a `bare` one", "`bare = true`")

    def test_a_picture_in_a_chart_points_to_the_cell_beside_it_and_to_a_panel(self):
        self.refused({"chart": {**CHART, "figure": "dot.png"}}, "does not take figure", "cells beside it", "`panel`")

    def test_a_chart_in_a_timeline_bar_points_to_the_cell_beside_the_timeline(self):
        bar = {"from": 0, "to": 1, "text": "T", "chart": CHART}
        self.refused({"timeline": {"periods": ["1", "2"], "lanes": [{"name": "L", "bars": [bar]}]}},
                     "does not take chart", "cell beside the timeline")

    def test_two_parts_in_one_cell_point_to_rows_and_to_a_panel(self):
        self.refused({"text": "words", "chart": CHART}, "one part per cell", "`rows`", "`panel`")


if __name__ == "__main__":
    unittest.main()
