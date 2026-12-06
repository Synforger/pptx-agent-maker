"""Where a link ends on a cell: on the box the part is drawn in, not on the empty rest of the cell.

見張るのは 1 つ ― マスより低く描く部品 (= カード・表・文章・要点・木・絵) に向かう矢印が、マスの高さの真ん中ではなく、
その部品が描かれた箱に付くこと (= 横に並ぶグラフが高い段で、低い表の隣に立つ矢印は、表の行に届く)。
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
from support.pages import box_of, build, named  # noqa: E402

CHART = {"kind": "column", "y": "count", "categories": ["A", "B"], "series": [{"name": "count", "values": [3, 5]}]}


def row(*cells, **more):
    return {"cells": list(cells), **more}


def chart_then(part):
    """A page of one row: a chart that takes the height of the row, and `part` (= named `b`) beside it, linked from the chart."""
    return build({"type": "compose", "title": "A page", "links": [{"from": "a", "to": "b"}],
                  "rows": [row({"id": "a", "chart": CHART}, {"id": "b", **part})]})


def arrow_end(page):
    """Where the one arrow of the page ends (= the other lines are what a part draws inside itself, a tree's branches)."""
    (line,) = [e for e in page.build() if e.kind == "line" and e.arrow]
    return line.end


def lands_in(page, rect):
    """Whether the arrow goes in at the left edge of `rect`, at a height the rect covers."""
    x, y = arrow_end(page)
    return x == rect.left and rect.top <= y <= rect.top + rect.height


class AnArrowEndsOnWhatIsDrawn(unittest.TestCase):
    """A part that stands lower than its cell takes the arrow itself; a part that fills the cell takes it as ever."""

    def test_a_table_beside_a_tall_chart_takes_the_arrow_at_its_own_rows(self):
        page = chart_then({"table": [["h1", "h2"], ["a", "b"]]})
        (table,) = [e for e in page.build() if e.kind == "table"]
        self.assertTrue(lands_in(page, table.rect), (arrow_end(page), table.rect))

    def test_a_text_takes_the_arrow_at_its_words(self):
        page = chart_then({"text": "Words"})
        self.assertTrue(lands_in(page, named(page, "Words").rect), (arrow_end(page), named(page, "Words").rect))

    def test_a_card_in_a_row_the_chart_makes_tall_takes_the_arrow_at_its_box(self):
        page = chart_then({"card": {"heading": "B", "body": "words"}})
        self.assertTrue(lands_in(page, box_of(page, "B").rect), (arrow_end(page), box_of(page, "B").rect))

    def test_a_tree_takes_the_arrow_between_its_root_and_its_last_leaf(self):
        page = chart_then({"tree": {"heading": "Root", "children": [{"heading": "Leaf"}]}})
        root, leaf = box_of(page, "Root").rect, box_of(page, "Leaf").rect
        self.assertTrue(root.top <= arrow_end(page)[1] <= leaf.top + leaf.height, (arrow_end(page), root, leaf))

    def test_a_picture_takes_the_arrow_at_the_picture_and_its_caption(self):
        page = chart_then({"figure": "wide.png", "caption": "Caption"})
        (picture,) = [e for e in page.build() if e.kind == "figure"]
        caption = named(page, "Caption").rect
        _x, y = arrow_end(page)
        self.assertTrue(picture.rect.top <= y <= caption.top + caption.height, (arrow_end(page), picture.rect, caption))

    def test_a_panel_still_takes_the_arrow_at_its_box(self):
        page = chart_then({"panel": {"heading": "Box", "rows": [row({"text": "inside"})]}})
        (panel,) = [e for e in page.build() if e.kind == "panel"]
        self.assertTrue(lands_in(page, panel.rect), (arrow_end(page), panel.rect))


if __name__ == "__main__":
    unittest.main()
