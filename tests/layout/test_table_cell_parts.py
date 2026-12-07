"""A cell of a table's body rows may hold a part instead of words: a picture, points, a card, voices or a `bare` chart.

部品を持つ表は `table_columns` で列を割り、行は字の段数と部品の高さの大きい方。部品はセルの上に別の図形として
重なり (= 印 `cell-part`)、セルの字は空のまま (= 部品のセルの印の型)。置けない所 (= 見出しの行・地の濃さを言った
セル・頁の表と `board`) と置けない部品は、どこに何なら置けるかを言って止まる。部品の字は、行の地の上で読める色。
"""

from __future__ import annotations

#: written when a page of words in boxes alone could be built (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True


import dataclasses
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import build  # noqa: E402

from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.parts.elements import Chart, Figure, Table, Text  # noqa: E402
from pptx_agent_maker.layout.tokens import contrast, reading_floor  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402

SHARES = [1, 1, 2]
COLUMN = {"kind": "column", "bare": True, "categories": ["Q1", "Q2", "Q3"],
          "series": [{"name": "Orders", "values": [3, 5, 4]}]}
BAR = {"kind": "bar", "bare": True, "categories": ["North", "South", "East"],
       "series": [{"name": "Share", "values": [5, 3, 2]}]}


def page(rows, *, shares=SHARES, theme=DEFAULT):
    """A compose page whose one cell holds the table `rows`, and a picture under it (= the figure of the page)."""
    cell = {"table": rows} | ({"table_columns": shares} if shares else {})
    return build({"type": "compose", "title": "Parts in a table", "rows": [{"cells": [cell]}]}, theme)


def table_of(built) -> Table:
    return next(element for element in built.build() if isinstance(element, Table))


def parts_of(built) -> list:
    return [element for element in built.build() if element.tag == "cell-part"]


def cell_rect(table: Table, row: int, column: int) -> tuple[int, int, int, int]:
    """(left, top, right, bottom) of one cell of the table as it was laid (= from its widths and its heights)."""
    left = table.rect.left + sum(table.widths[:column])
    top = table.rect.top + sum(table.heights[:row])
    return left, top, left + table.widths[column], top + table.heights[row]


class ACellHoldsAPart(unittest.TestCase):

    def test_a_table_whose_cells_hold_no_part_writes_no_row_heights(self) -> None:
        table = table_of(page([["Name", "Score", "Note"], ["Spring", "48", "-"]], shares=None))
        self.assertEqual(table.heights, ())

    def test_the_cell_that_holds_a_part_writes_no_words(self) -> None:
        table = table_of(page([["Name", "Shape", "Note"], ["Bracket", {"figure": "wide.png"}, "-"]]))
        self.assertEqual(table.rows[1][1], "")

    def test_a_row_is_as_tall_as_the_picture_its_cell_holds_at_the_column_width(self) -> None:
        table = table_of(page([["Name", "Shape", "Note"], ["Bracket", {"figure": "wide.png"}, "-"]]))
        s = DEFAULT.spacing
        picture = round((table.widths[1] - 2 * s.cell_pad_x) / 4)          # wide.png is 16 x 4
        self.assertEqual(table.heights[1], picture + 2 * s.cell_pad_y)
        self.assertEqual(table.heights[0], DEFAULT.table_row_height())
        self.assertEqual(table.rect.height, sum(table.heights))

    def test_a_bare_column_chart_takes_two_lines_and_a_bare_bar_chart_a_line_a_category(self) -> None:
        table = table_of(page([["Name", "Total", "Trend"], ["North", "12", {"chart": COLUMN}],
                               ["All", "10", {"chart": BAR}]]))
        s, line = DEFAULT.spacing, DEFAULT.line_height()
        self.assertEqual(table.heights[1], 2 * line + 2 * s.gap_s + 2 * s.cell_pad_y)
        self.assertEqual(table.heights[2], 3 * line + 2 * s.gap_s + 2 * s.cell_pad_y)

    def test_the_words_of_a_row_win_when_they_are_taller_than_its_part(self) -> None:
        long = "a note long enough to wrap " * 12
        table = table_of(page([["Name", "Shape", "Note"], ["Bracket", {"figure": "wide.png"}, long]], shares=[1, 1, 1]))
        words = DEFAULT.table_row_heights([["Name", "Shape", "Note"], ["Bracket", "", long]], list(table.widths))
        self.assertEqual(table.heights[1], words[1])

    def test_every_part_is_marked_and_stands_inside_its_cell_less_the_padding(self) -> None:
        built = page([["Name", "Shape", "Trend"], ["Bracket", {"figure": "wide.png", "caption": "Front"},
                                                   {"chart": COLUMN}]])
        table, parts = table_of(built), parts_of(built)
        self.assertEqual({type(part) for part in parts} >= {Figure, Chart}, True)
        s = DEFAULT.spacing
        for part in parts:
            column = 1 if part.rect.left < table.rect.left + sum(table.widths[:2]) else 2
            left, top, right, bottom = cell_rect(table, 1, column)
            with self.subTest(part=part.kind):
                self.assertGreaterEqual(part.rect.left, left + s.cell_pad_x)
                self.assertLessEqual(part.rect.right, right - s.cell_pad_x)
                self.assertGreaterEqual(part.rect.top, top + s.cell_pad_y)
                self.assertLessEqual(part.rect.bottom, bottom - s.cell_pad_y)

    def test_points_a_card_and_voices_stand_in_a_cell(self) -> None:
        built = page([["Name", "What", "Note"],
                      ["A", {"points": ["one", "two"]}, "-"],
                      ["B", {"card": {"heading": "Kept", "body": "as it was"}}, "-"],
                      ["C", {"voices": [{"who": "Ana", "text": "It works"}]}, "-"]], shares=[1, 2, 1])
        self.assertTrue(parts_of(built))


class WhereAPartCannotStand(unittest.TestCase):

    def stops(self, rows, *said, shares=SHARES, kind=PageTypeError) -> None:
        with self.assertRaises(kind) as stopped:
            page(rows, shares=shares)
        for words in said:
            self.assertIn(words, str(stopped.exception))

    def test_a_part_in_the_heading_row(self) -> None:
        self.stops([["Name", {"figure": "wide.png"}, "Note"], ["a", "b", "c"]], "row 1, column 2", "heading row")

    def test_a_cell_of_text_alone(self) -> None:
        self.stops([["Name", "Shape", "Note"], ["a", {"text": "b"}, "c"]], "`text` goes with `shade`")

    def test_a_shaded_cell_with_a_part(self) -> None:
        self.stops([["Name", "Shape", "Note"], ["a", {"text": "b", "shade": 2, "figure": "wide.png"}, "c"]],
                   "`shade`", "one part")

    def test_a_chart_that_is_not_bare(self) -> None:
        self.stops([["Name", "Shape", "Note"], ["a", {"chart": {**COLUMN, "bare": False}}, "c"]], "`bare = true`")

    def test_a_bare_chart_with_notes(self) -> None:
        self.stops([["Name", "Shape", "Note"], ["a", {"chart": {**BAR, "notes": ["x", "y", "z"]}}, "c"]], "`notes`")

    def test_a_part_whose_height_its_width_does_not_decide(self) -> None:
        for name, cell in (("table", {"table": [["x"], ["y"]]}), ("text", {"text": "words", "tone": "accent"}),
                           ("ring", {"ring": [["A", "a"], ["B", "b"]]})):
            with self.subTest(part=name):
                self.stops([["Name", "Shape", "Note"], ["a", cell, "c"]], "row 2, column 2")

    def test_a_nested_table_names_what_a_cell_holds(self) -> None:
        self.stops([["Name", "Shape", "Note"], ["a", {"table": [["x"], ["y"]]}, "c"]],
                   "a table does not stand in a table cell", "`bare` chart")

    def test_an_id_and_layers(self) -> None:
        for key in ("id", "layers"):
            with self.subTest(key=key):
                self.stops([["Name", "Shape", "Note"], ["a", {"figure": "wide.png", key: "x"}, "c"]], f"`{key}`")

    def test_a_legend(self) -> None:
        self.stops([["Name", "Shape", "Note"], ["a", {"legend": True}, "c"]], "legend")

    def test_a_card_that_holds_rows(self) -> None:
        card = {"heading": "H", "body": "b", "rows": [{"cells": [{"figure": "wide.png"}]}]}
        self.stops([["Name", "Shape", "Note"], ["a", {"card": card}, "c"]], "holds no `rows`")

    def test_a_picture_named_by_marks_has_no_height_from_its_width(self) -> None:
        self.stops([["Name", "Shape", "Note"], ["a", {"figure": "wide.png", "marks": [[0.5, 0.5, "x"]]}, "c"]],
                   "cannot be told from its width")

    def test_a_table_with_parts_and_no_ratio(self) -> None:
        self.stops([["Name", "Shape", "Note"], ["a", {"figure": "wide.png"}, "c"]], "`table_columns`", shares=None)

    def test_a_board_and_the_table_under_a_body(self) -> None:
        rows = [["Name", "Shape"], ["a", {"figure": "wide.png"}]]
        for spec in ({"type": "board", "title": "x", "table": rows},
                     {"type": "compose", "title": "x", "rows": [{"cells": [{"board": {"table": rows}}]}]}):
            with self.subTest(type=spec["type"]):
                with self.assertRaises(PageTypeError) as stopped:
                    build(spec)
                self.assertTrue("`compose` cell" in str(stopped.exception)
                                or "`board`'s cells hold words only" in str(stopped.exception))


class ThePartsWordsReadOnTheirRow(unittest.TestCase):

    def test_a_caption_on_a_deep_stripe_takes_a_colour_that_reads_there(self) -> None:
        deep = dataclasses.replace(DEFAULT, palette=dataclasses.replace(DEFAULT.palette, band="1A1A1A"))
        # 縞は本文の 2 行目から (= 本文の 1 行目は紙の地)
        built = page([["Name", "Shape", "Note"], ["Cap", "-", "-"],
                      ["Bracket", {"figure": "wide.png", "caption": "Front"}, "-"]], theme=deep)
        caption = next(part for part in parts_of(built) if isinstance(part, Text) and part.text == "Front")
        self.assertGreaterEqual(contrast(caption.colour, "1A1A1A"), reading_floor(caption.size))

    def test_a_caption_that_reads_keeps_its_colour(self) -> None:
        built = page([["Name", "Shape", "Note"], ["Bracket", {"figure": "wide.png", "caption": "Front"}, "-"]])
        caption = next(part for part in parts_of(built) if isinstance(part, Text) and part.text == "Front")
        self.assertEqual(caption.colour, DEFAULT.palette.muted)

    def test_the_words_inside_a_card_keep_the_colour_of_the_card(self) -> None:
        deep = dataclasses.replace(DEFAULT, palette=dataclasses.replace(DEFAULT.palette, band="1A1A1A"))
        rows = [["Name", "What", "Note"], ["A", "-", "-"], ["B", {"card": {"heading": "Kept", "body": "as it was"}}, "-"]]
        built, plain = page(rows, shares=[1, 2, 1], theme=deep), page(rows, shares=[1, 2, 1])
        words = [part.colour for part in parts_of(built) if isinstance(part, Text)]
        self.assertEqual(words, [part.colour for part in parts_of(plain) if isinstance(part, Text)])


if __name__ == "__main__":
    unittest.main()
