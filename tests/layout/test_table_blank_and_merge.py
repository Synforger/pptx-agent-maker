"""A table cell can be left empty on purpose (`{ blank = true }`) and can be one with the cell above it (`{ merge = "up" }`).

* `blank` ― a cell with no words that the writer meant: it is placed as it is, while a cell left empty by
  forgetting (= `""`, a space, a full-width space) is still refused.
* `merge = "up"` ― the cell is the cell above it, as a table's rowSpan. Written under it again, it joins three rows.
  Its words, ground and the colour of its words are the top cell's, no rule runs through it, and its words need
  only fit the rows it spans together.
"""

from __future__ import annotations

#: written when a page of words in boxes alone could be built (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True


import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from support.pages import asset, build  # noqa: E402

from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.geometry import Rect, cm  # noqa: E402
from pptx_agent_maker.layout.parts.elements import Table  # noqa: E402
from pptx_agent_maker.layout.tokens import Blank, Merge, merged_rows, theme_from  # noqa: E402
from pptx_agent_maker.layout.types import PageTypeError  # noqa: E402
from pptx_agent_maker.layout.types.core.read import read_cell, read_table  # noqa: E402

UP = {"merge": "up"}
BLANK = {"blank": True}
PLAIN = theme_from({"table_look": "plain"})
INK = theme_from({"table_look": "plain", "shade_look": "ink"})

ROWS = [["規模", "種別", "値"],
        ["64 本級", "単体", {"text": "100.0", "shade": 4}],
        [UP, "融合", {"text": "90.0", "shade": 1}],
        ["128 本級", "単体", BLANK],
        [UP, "融合", "-"]]


def table_of(spec: dict, theme=DEFAULT) -> Table:
    return next(e for e in build(spec, theme).build() if isinstance(e, Table))


def board(rows: list, **more) -> dict:
    return {"type": "board", "title": "だい", "table": rows, **more}


def baked(rows: list, theme=DEFAULT) -> str:
    """The XML of the first slide of a deck holding this table."""
    from pptx_agent_maker.write import add_page, new_deck, save

    with tempfile.TemporaryDirectory() as tmp:
        deck = new_deck(theme)
        page = build(board(rows), theme)
        add_page(deck, page.build(), page.theme)
        with zipfile.ZipFile(save(deck, Path(tmp) / "merged.pptx")) as archive:
            return archive.read("ppt/slides/slide1.xml").decode("utf-8")


def cells_of(xml: str) -> list[list[str]]:
    return [re.findall(r"<a:tc[ >].*?</a:tc>", row, re.S) for row in re.findall(r"<a:tr .*?</a:tr>", xml, re.S)]


class WhatACellSays(unittest.TestCase):
    def test_a_blank_cell_is_a_cell_left_empty_on_purpose(self) -> None:
        cell = read_cell(BLANK, "a cell")
        self.assertIsInstance(cell, Blank)
        self.assertEqual("", cell)

    def test_blank_is_true_and_nothing_else(self) -> None:
        for blank in (False, 1, "true", None, "", 0):
            with self.subTest(blank=blank), self.assertRaises(PageTypeError) as refused:
                read_cell({"blank": blank}, "table: row 2, column 3")
            self.assertIn("table: row 2, column 3", str(refused.exception))
            self.assertIn("blank", str(refused.exception))

    def test_a_merge_is_the_cell_above(self) -> None:
        cell = read_cell(UP, "a cell")
        self.assertIsInstance(cell, Merge)
        self.assertEqual("", cell)

    def test_merge_is_up_and_nothing_else(self) -> None:
        for merge in ("down", "left", "Up", True, 1, None, ""):
            with self.subTest(merge=merge), self.assertRaises(PageTypeError) as refused:
                read_cell({"merge": merge}, "table: row 2, column 3")
            self.assertIn("table: row 2, column 3", str(refused.exception))
            self.assertIn("merge", str(refused.exception))

    def test_a_blank_or_a_merge_stands_alone(self) -> None:
        for cell in ({"blank": True, "text": "a"}, {"merge": "up", "mark": "ok"}, {"blank": True, "merge": "up"}):
            with self.subTest(cell=cell), self.assertRaises(PageTypeError):
                read_cell(cell, "a cell")

    def test_what_a_cell_may_be_is_said_whole_when_it_is_refused(self) -> None:
        with self.assertRaises(PageTypeError) as refused:
            read_cell({"colour": "red"}, "a cell")
        for way in ("blank", "merge"):
            self.assertIn(way, str(refused.exception))


class ForgottenCellsAreStillRefused(unittest.TestCase):
    def test_an_empty_cell_that_nobody_meant_is_stopped(self) -> None:
        for empty in ("", " ", "　"):
            with self.subTest(empty=repr(empty)), self.assertRaises(ValueError) as refused:
                build(board([["a", "b"], ["x", empty]])).build()
            self.assertIn("empty cell at row 1, column 1", str(refused.exception))

    def test_a_blank_is_let_through_and_a_table_of_it_is_a_table(self) -> None:
        table = table_of(board([["a", "b"], ["x", BLANK]]))
        self.assertEqual(("x", ""), table.rows[1])


class WhatAMergeCovers(unittest.TestCase):
    def test_a_table_knows_which_cells_stand_over_the_cells_under_them(self) -> None:
        self.assertEqual({(1, 0): 2, (3, 0): 2}, table_of(board(ROWS)).spans)

    def test_three_rows_written_down_the_column_join_into_one(self) -> None:
        rows = [["a", "b"], ["x", "1"], [UP, "2"], [UP, "3"], ["y", "4"]]
        self.assertEqual({(1, 0): 3}, table_of(board(rows)).spans)

    def test_a_table_with_no_merge_has_no_span(self) -> None:
        self.assertEqual({}, table_of(board([["a", "b"], ["x", "1"]])).spans)

    def test_a_merge_may_stand_under_a_cell_of_any_kind(self) -> None:
        for top in ("words", {"text": "5", "shade": 2}, {"mark": "ok"}, {"harvey": 3}, BLANK):
            with self.subTest(top=top):
                table = table_of(board([["a", "b"], [top, "1"], [UP, "2"]]))
                self.assertEqual({(1, 0): 2}, table.spans)

    def test_the_cells_of_the_other_columns_stay_their_own(self) -> None:
        self.assertEqual(("融合",), (table_of(board(ROWS)).rows[2][1],))

    def test_two_columns_may_merge_apart(self) -> None:
        rows = [["a", "b", "c"], ["x", "p", "1"], [UP, "q", UP], ["y", "r", "2"]]
        self.assertEqual({(1, 0): 2, (1, 2): 2}, table_of(board(rows)).spans)
        self.assertEqual({(1, 0): 2, (1, 2): 2}, merged_rows(read_table(rows, "table", asset)))


class WhatStopsAMerge(unittest.TestCase):
    def refused(self, rows: list, **more) -> str:
        with self.assertRaises((PageTypeError, ValueError)) as refused:
            build(board(rows, **more)).build()
        return str(refused.exception)

    def test_a_cell_of_the_heading_row_does_not_merge(self) -> None:
        said = self.refused([["a", UP], ["x", "y"]])
        self.assertIn("merge", said)
        self.assertIn("row 0, column 1", said)

    def test_the_first_row_under_the_heading_does_not_merge_into_it(self) -> None:
        said = self.refused([["a", "b"], [UP, "y"], ["z", "w"]])
        self.assertIn("heading", said)
        self.assertIn("row 1, column 0", said)

    def test_a_table_with_no_heading_row_may_merge_from_its_second_row(self) -> None:
        page = build(board([["a", "b"]]))
        page.build()
        placed = page.laid_table(Rect(0, 0, cm(20), cm(10)), [["x", "1"], [Merge(), "2"]], header=False)
        self.assertEqual({(0, 0): 2}, next(e for e in page.elements if isinstance(e, Table) and e.rect == placed.rect).spans)
        with self.assertRaises(ValueError) as refused:
            page.laid_table(Rect(0, 0, cm(20), cm(10)), [[Merge(), "1"], ["x", "2"]], header=False)
        self.assertIn("row 0, column 0", str(refused.exception))

    def test_a_merge_does_not_cross_a_band(self) -> None:
        rows = [["a", "b"], ["x", "1"], {"band": "分け"}, [UP, "2"]]
        said = self.refused(rows)
        self.assertIn("band", said)
        self.assertIn("row 3, column 0", said)

    def test_a_merge_into_a_cell_that_holds_a_part_is_refused(self) -> None:
        rows = [["a", "b"], [{"figure": "dot.png"}, "1"], [UP, "2"]]
        said = self.refused_in_compose(rows)
        self.assertIn("part", said)

    def refused_in_compose(self, rows: list) -> str:
        spec = {"type": "compose", "title": "だい", "rows": [{"cells": [{"table": rows, "table_columns": [1, 1]}]}]}
        with self.assertRaises((PageTypeError, ValueError)) as refused:
            build(spec).build()
        return str(refused.exception)


class AMergedCellIsOneCell(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.xml = baked(ROWS, PLAIN)
        cls.grid = cells_of(cls.xml)

    def test_the_top_cell_spans_the_rows_and_the_others_are_merged_into_it(self) -> None:
        self.assertIn('rowSpan="2"', self.grid[1][0])
        self.assertIn('vMerge="1"', self.grid[2][0])
        self.assertIn('rowSpan="2"', self.grid[3][0])
        self.assertIn('vMerge="1"', self.grid[4][0])
        self.assertNotIn("rowSpan", self.grid[1][1])

    def test_no_words_are_written_in_the_cell_that_is_merged_in(self) -> None:
        self.assertEqual([], re.findall(r"<a:t>.*?</a:t>", self.grid[2][0]))
        self.assertEqual(["<a:t>64 本級</a:t>"], re.findall(r"<a:t>.*?</a:t>", self.grid[1][0]))

    def test_three_rows_are_one_cell(self) -> None:
        xml = baked([["a", "b"], ["x", "1"], [UP, "2"], [UP, "3"], ["y", "4"]], PLAIN)
        grid = cells_of(xml)
        self.assertIn('rowSpan="3"', grid[1][0])
        self.assertIn('vMerge="1"', grid[2][0])
        self.assertIn('vMerge="1"', grid[3][0])
        self.assertNotIn("Span", grid[4][0] + grid[4][1])

    def sides(self, cell: str) -> dict[str, bool]:
        """Which sides of a cell carry a rule (= a coloured line), by side."""
        return {side: "<a:solidFill>" in (re.search(rf"<a:{side}\b.*?</a:{side}>", cell, re.S) or [""])[0]
                for side in ("lnL", "lnR", "lnT", "lnB")}

    def test_no_horizontal_rule_runs_through_a_merged_cell(self) -> None:
        top, under = self.sides(self.grid[1][0]), self.sides(self.grid[2][0])
        self.assertTrue(top["lnT"], "its top edge is a rule")
        self.assertFalse(under["lnT"], "the edge between the two rows is no rule")
        self.assertTrue(under["lnB"], "its bottom edge is a rule")
        self.assertTrue(top["lnB"], "the first cell says the bottom edge of the whole cell too (= LibreOffice reads it there)")
        for side in ("lnL", "lnR"):
            self.assertTrue(top[side] and under[side], "the sides stand")

    def test_a_cell_beside_it_keeps_every_rule(self) -> None:
        for r in (1, 2):
            self.assertEqual({"lnL": True, "lnR": True, "lnT": True, "lnB": True}, self.sides(self.grid[r][1]))

    def test_three_rows_have_a_rule_only_at_the_top_and_the_bottom(self) -> None:
        grid = cells_of(baked([["a", "b"], ["x", "1"], [UP, "2"], [UP, "3"], ["y", "4"]], PLAIN))
        self.assertEqual([(True, True), (False, False), (False, True)],
                         [(self.sides(grid[r][0])["lnT"], self.sides(grid[r][0])["lnB"]) for r in (1, 2, 3)])

    def test_the_cell_at_its_foot_still_has_its_rule_above(self) -> None:
        self.assertTrue(self.sides(self.grid[3][0])["lnT"])


class TheGroundAndTheWordsAreTheTopCells(unittest.TestCase):
    def ground(self, cell: str) -> str:
        return re.search(r'<a:tcPr[^>]*>.*?</a:ln\w>\s*<a:solidFill><a:srgbClr val="([0-9A-F]{6})"', cell, re.S).group(1)

    def test_a_merged_cell_stands_on_the_ground_of_its_top_cell(self) -> None:
        rows = [["a", "b"], [{"text": "9", "shade": 4}, "1"], [UP, "2"], ["z", "3"], [UP, "4"]]
        for theme in (DEFAULT, PLAIN, INK):
            with self.subTest(look=theme.table_look, shade=theme.shade_look):
                grid = cells_of(baked(rows, theme))
                self.assertEqual(self.fill(grid[1][0]), self.fill(grid[2][0]))
                self.assertEqual(theme.palette.shade(4, theme.shade_look), self.fill(grid[2][0]))
                self.assertNotEqual(self.fill(grid[1][0]), self.fill(grid[3][0]))
                self.assertEqual(self.fill(grid[3][0]), self.fill(grid[4][0]))

    @staticmethod
    def fill(cell: str) -> str:
        properties = re.search(r"<a:tcPr\b.*?</a:tcPr>", cell, re.S).group(0)
        body = re.sub(r"<a:ln[LRTB]\b.*?</a:ln[LRTB]>", "", properties, flags=re.S)
        return re.search(r'<a:srgbClr val="([0-9A-F]{6})"', body).group(1)

    def test_its_words_are_in_the_colour_that_reads_on_that_ground(self) -> None:
        rows = [["a", "b"], [{"text": "9", "shade": 4}, "1"], [UP, "2"]]
        grid = cells_of(baked(rows, INK))
        ink = re.search(r'<a:rPr[^>]*>.*?<a:srgbClr val="([0-9A-F]{6})"', grid[1][0], re.S).group(1)
        self.assertEqual(INK.palette.shade_words(INK.palette.shade(4, "ink"), "ink", INK.type.body), ink)


class RowsAreTallEnoughForWhatTheyHold(unittest.TestCase):
    LONG = "とても長い言葉が何行にも折れて、結合した行の高さの合計に収まるかどうかを確かめるための文章です。" * 2
    WIDTHS = DEFAULT.shared_widths([1, 12], cm(20))

    def heights(self, rows: list) -> list[int]:
        return DEFAULT.table_row_heights(read_table(rows, "table", asset), self.WIDTHS)

    def test_the_words_of_a_merged_cell_do_not_stretch_its_first_row(self) -> None:
        self.assertEqual(self.heights([["a", "b"], ["x", "1"], ["y", "2"]]),
                         self.heights([["a", "b"], ["x", "1"], [UP, "2"]]))

    def test_words_that_fit_the_rows_together_add_no_height(self) -> None:
        theme = DEFAULT
        words = "あ" * 4
        self.assertEqual(2, theme.wraps(words, self.WIDTHS[0] - 2 * theme.spacing.cell_pad_x))
        self.assertEqual(self.heights([["a", "b"], ["x", "1"], ["y", "2"]]),
                         self.heights([["a", "b"], [words, "1"], [UP, "2"]]))

    def test_words_that_do_not_fit_the_rows_together_grow_the_last_row_by_what_is_short(self) -> None:
        theme = DEFAULT
        heights = self.heights([["a", "b"], [self.LONG, "1"], [UP, "2"]])
        plain = self.heights([["a", "b"], ["x", "1"], ["y", "2"]])
        need = (theme.wraps(self.LONG, self.WIDTHS[0] - 2 * theme.spacing.cell_pad_x) * theme.line_height()
                + 2 * theme.spacing.cell_pad_y)
        self.assertGreater(need, plain[1] + plain[2], "the words are longer than the two rows")
        self.assertEqual(plain[1], heights[1], "the first row stays")
        self.assertEqual(need, heights[1] + heights[2], "the rows together just hold the words")

    def test_a_blank_row_is_as_tall_as_a_row_of_words(self) -> None:
        self.assertEqual(self.heights([["a", "b"], ["x", "1"]]), self.heights([["a", "b"], [BLANK, BLANK]]))


class AnEmptyCellDoesNotStretchItsRow(unittest.TestCase):
    def test_every_cell_without_words_ends_its_paragraph_at_the_size_of_the_body(self) -> None:
        grid = cells_of(baked(ROWS, PLAIN))
        size = f'sz="{round(DEFAULT.type.body * 100)}"'
        for r, c in ((2, 0), (3, 2)):
            with self.subTest(row=r, column=c):
                self.assertRegex(grid[r][c], rf"<a:endParaRPr[^>]*{size}")
