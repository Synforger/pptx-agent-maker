"""A table whose cells hold parts, as the deck has it: each part's shapes inside its cell, read by two checks.

書き出した pptx で、印 `cell-part` の図形が、字の無いセルの枠 (= 列の幅と行の高さを XML から足した矩形) の
内側に在ることを数で見る。空のセルの検査 (`empty_cells`) はその図形の在るセルを数えず、部品を外すと数える。
字の読みやすさの検査 (`contrast`) は、表の上に置いた字の地をセルの塗りで読む。
"""

from __future__ import annotations

#: written when a page of words in boxes alone could be built (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True


import dataclasses
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import build  # noqa: E402

from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker._common.slide import read  # noqa: E402
from pptx_agent_maker.checks._internal.table_cells import table_cells  # noqa: E402
from pptx_agent_maker.checks.rules import contrast, empty_cells  # noqa: E402
from pptx_agent_maker.layout.parts.elements import Text, name_tag  # noqa: E402
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402

COLUMN = {"kind": "column", "bare": True, "categories": ["Q1", "Q2", "Q3"],
          "series": [{"name": "Orders", "values": [3, 5, 4]}]}
ROWS = [["Name", "Shape", "Trend"], ["Cap", "-", "-"],
        ["Bracket", {"figure": "wide.png", "caption": "Front"}, {"chart": COLUMN}]]
DEEP = dataclasses.replace(DEFAULT, palette=dataclasses.replace(DEFAULT.palette, band="1A1A1A"))
SHAPE_NAME = re.compile(r'<p:cNvPr\b[^>]*\bname="([^"]*)"')


def elements(theme=DEFAULT) -> list:
    return build({"type": "compose", "title": "Parts in a table",
                  "rows": [{"cells": [{"table": ROWS, "table_columns": [1, 1, 2]}]}]}, theme).build()


def written(placed: list, folder: Path, theme=DEFAULT) -> Path:
    deck = new_deck(theme)
    add_page(deck, placed, theme)
    return save(deck, folder / "deck.pptx")


def tag(shape) -> str | None:
    found = SHAPE_NAME.search(shape.xml)
    tagged = name_tag(found.group(1)) if found else None
    return tagged[0] if tagged else None


class ThePartsStandInsideTheirCells(unittest.TestCase):

    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp())

    def test_every_marked_shape_lies_inside_a_cell_that_holds_no_words(self) -> None:
        (page,) = read(written(elements(), self.folder))
        shapes = page.shapes()
        cells = [cell for shape in shapes for cell in table_cells(shape)]
        marked = [shape for shape in shapes if tag(shape) == "cell-part"]
        self.assertEqual(len(marked), 3)                       # the picture, its caption and the chart
        for shape in marked:
            holding = [cell for cell in cells if cell.covers(shape)]
            with self.subTest(shape=shape.kind):
                self.assertEqual(len(holding), 1)
                self.assertEqual(holding[0].words, "")
                self.assertEqual((holding[0].row, holding[0].column) in {(2, 1), (2, 2)}, True)

    def test_the_rows_are_written_at_the_heights_the_page_laid(self) -> None:
        placed = elements()
        table = next(element for element in placed if element.kind == "table")
        (page,) = read(written(placed, self.folder))
        frame = next(shape for shape in page.shapes() if table_cells(shape))
        heights = sorted({(cell.row, cell.height) for cell in table_cells(frame)})
        self.assertEqual(tuple(height for _row, height in heights), table.heights)


class TheChecksReadTheCellsThePartsStandOn(unittest.TestCase):

    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp())

    def test_a_cell_a_part_stands_in_is_not_blank(self) -> None:
        self.assertEqual(empty_cells.run(written(elements(), self.folder)), [])

    def test_a_cell_whose_part_is_gone_is_blank(self) -> None:
        bare = [element for element in elements() if element.tag != "cell-part"]
        found = empty_cells.run(written(bare, self.folder))
        self.assertEqual(sorted(finding.what for finding in found),
                         ["row 3 column 2 ('Bracket')", "row 3 column 3 ('Bracket')"])

    def test_words_over_a_table_are_read_on_the_ground_of_their_cell(self) -> None:
        # 深い縞の行に、読めない色の名を書いた頁 (= 組む側の色の直しを外した形)。頁の背景 (= 白) と比べると通る
        placed = [dataclasses.replace(element, colour="333333")
                  if isinstance(element, Text) and element.tag == "cell-part" else element
                  for element in elements(DEEP)]
        found = contrast.run(written(placed, self.folder, DEEP))
        self.assertEqual([finding.what for finding in found], ["'Front' #333333 on #1A1A1A"])

    def test_words_that_read_on_their_cell_pass(self) -> None:
        self.assertEqual(contrast.run(written(elements(DEEP), self.folder, DEEP)), [])


if __name__ == "__main__":
    unittest.main()
