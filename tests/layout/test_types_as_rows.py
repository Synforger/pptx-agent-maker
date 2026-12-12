"""The page types written as compose rows: each type builds the page the rows it expands to would build, and keeps its keys.

見張るのは、型が `compose` の段への展開として登録されていること (= 描く道は `compose` の 1 本) と、展開した頁が型の
今までの頁と同じであること。型ごとの節が、その型の展開の決まり (= `board` は最初の空の段、など) を 1 つずつ固定する。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import box_of, build, named  # noqa: E402

from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.tokens import theme_from  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402

TABLE = [["Part", "Is"], ["board", "a table"]]


def of_kind(built, kind):
    return [element for element in built.build() if element.kind == kind]


class ABoardIsAnEmptyRowThenItsTable(unittest.TestCase):
    """`board`: the table is the body, set `gap_m` under the top of the body as a table under a body is."""

    def board(self, **extra):
        return build({"type": "board", "title": "A page", "table": TABLE, "no_figure": "the table alone", **extra})

    def test_it_is_the_page_of_an_empty_row_and_a_table_in_the_next(self) -> None:
        rows = [{"cells": [{"text": ""}]}, {"above": "m", "cells": [{"table": TABLE}]}]
        written = build({"type": "compose", "title": "A page", "rows": rows, "no_figure": "the table alone"})
        self.assertEqual(written.build(), self.board().build())

    def test_the_table_stands_a_gap_under_the_top_of_the_body(self) -> None:
        built = self.board()
        self.assertEqual(built.body.top + DEFAULT.spacing.gap_m, of_kind(built, "table")[0].rect.top)

    def test_it_is_placed_once(self) -> None:
        self.assertEqual(1, len(of_kind(self.board(note="How to read"), "table")))

    def test_the_points_and_the_reading_follow_it_at_the_small_gap(self) -> None:
        built = self.board(points=["One", "Two"], note="How to read")
        table, points = of_kind(built, "table")[0].rect, of_kind(built, "points")[0].rect
        self.assertEqual(table.bottom + DEFAULT.spacing.gap_s, points.top)
        self.assertEqual(points.bottom + DEFAULT.spacing.gap_s, named(built, "How to read").rect.top)

    def test_the_columns_of_the_table_are_read(self) -> None:
        shares = self.board(table_columns=[1, 3])
        even = self.board()
        self.assertNotEqual(of_kind(shares, "table")[0], of_kind(even, "table")[0])


class PicturesAsRows(unittest.TestCase):
    """`figure`, `figures`, `figure_grid`: rows of `figure` cells, each standing in the middle of its cell."""

    def composed(self, rows):
        return build({"type": "compose", "title": "A page", "rows": rows})

    def test_a_figure_is_one_picture_in_the_middle_of_a_row_that_takes_the_body(self) -> None:
        written = self.composed([{"cells": [{"figure": "wide.png", "caption": "Seen", "valign": "middle"}]}])
        page = build({"type": "figure", "title": "A page", "figure": "wide.png", "caption": "Seen"})
        self.assertEqual(written.build(), page.build())

    def test_figures_stand_side_by_side_a_gap_apart_and_each_keeps_its_name(self) -> None:
        cells = [{"figure": "wide.png", "valign": "middle", "caption": "One"},
                 {"figure": "dot.png", "valign": "middle"}]
        written = self.composed([{"gap": "m", "cells": cells}])
        page = build({"type": "figures", "title": "A page", "figures": [["wide.png", "One"], "dot.png"]})
        self.assertEqual(written.build(), page.build())

    def test_one_picture_is_not_figures(self) -> None:
        with self.assertRaises(PageTypeError) as stopped:
            build({"type": "figures", "title": "A page", "figures": ["wide.png"]})
        self.assertIn("at least two images", str(stopped.exception))

    def test_a_grid_keeps_the_width_of_a_column_in_a_row_that_is_short(self) -> None:
        page = build({"type": "figure_grid", "title": "A page", "columns": 2, "figures": ["dot.png"] * 3})
        pictures = of_kind(page, "figure")
        self.assertEqual(3, len(pictures))
        self.assertEqual(pictures[0].rect.width, pictures[2].rect.width)

    def test_a_grid_is_rows_a_small_gap_apart_each_row_a_share_of_the_body(self) -> None:
        cells = [[{"figure": "dot.png", "valign": "middle"}] * 2, [{"figure": "dot.png", "valign": "middle"}, {"text": ""}]]
        written = self.composed([{"gap": "s", "above": "s", "weight": 1, "cells": row} for row in cells])
        page = build({"type": "figure_grid", "title": "A page", "columns": 2, "figures": ["dot.png"] * 3})
        self.assertEqual(written.build(), page.build())

    def test_no_column_is_refused(self) -> None:
        with self.assertRaises(PageTypeError) as stopped:
            build({"type": "figure_grid", "title": "A page", "columns": 0, "figures": ["dot.png"]})
        self.assertIn("`columns` must be at least 1", str(stopped.exception))


class ATimelineIsOneCell(unittest.TestCase):
    """`timeline`: its bars are not cells of a grid, so it is written as one row holding one cell that draws it."""

    PLAN = {"periods": ["Now", "Next"], "lanes": [{"name": "Work", "bars": [{"from": 0, "to": 1, "text": "Decide"}]}]}

    def test_the_page_is_the_page_of_a_row_that_holds_the_timeline(self) -> None:
        written = build({"type": "compose", "title": "A page", "rows": [{"cells": [{"timeline": self.PLAN}]}]})
        page = build({"type": "timeline", "title": "A page", **self.PLAN})
        self.assertEqual(written.build(), page.build())

    def test_a_table_added_to_it_stands_under_what_it_used(self) -> None:
        page = build({"type": "timeline", "title": "A page", **self.PLAN, "table": TABLE})
        bars = max(element.rect.bottom for element in page.build() if element.kind == "bar")
        self.assertEqual(1, len(of_kind(page, "table")))
        self.assertGreater(of_kind(page, "table")[0].rect.top, bars)

    def test_a_key_the_timeline_does_not_read_is_refused_by_name(self) -> None:
        with self.assertRaises(PageTypeError) as stopped:
            build({"type": "timeline", "title": "A page", **self.PLAN, "colour": "red"})
        self.assertIn("does not take colour", str(stopped.exception))


class CardsAsRows(unittest.TestCase):
    """`cards`: rows of `card_columns` cards, every row as tall as the tallest card, a picture under them if one is written."""

    WORDS = "words that wrap over a few lines " * 3
    CARDS = [["One", WORDS], ["Two", "short"], ["Three", "short"]]

    def cards(self, theme=DEFAULT, **extra):
        return build({"type": "cards", "title": "A page", "cards": self.CARDS, "figure": "wide.png", **extra}, theme)

    def test_every_row_is_as_tall_as_the_tallest_card(self) -> None:
        built = self.cards(card_columns=2)
        one, three = box_of(built, "One").rect, box_of(built, "Three").rect
        self.assertEqual(one.height, three.height)
        self.assertEqual(DEFAULT.spacing.gap_m, three.top - one.bottom)

    def test_the_cards_of_a_row_stand_a_gap_apart_and_the_last_row_takes_the_whole_width(self) -> None:
        built = self.cards(card_columns=2)
        one, two, three = (box_of(built, heading).rect for heading in ("One", "Two", "Three"))
        self.assertEqual(DEFAULT.spacing.gap_m, two.left - one.right)
        self.assertEqual(one.left, three.left)
        self.assertEqual(two.right, three.right)

    def test_without_columns_they_stand_in_one_row(self) -> None:
        built = self.cards()
        tops = {box_of(built, heading).rect.top for heading in ("One", "Two", "Three")}
        self.assertEqual(1, len(tops))

    def test_the_picture_takes_what_is_left_under_them(self) -> None:
        built = self.cards(card_columns=2)
        cards_bottom = box_of(built, "Three").rect.bottom
        self.assertGreaterEqual(of_kind(built, "figure")[0].rect.top, cards_bottom + DEFAULT.spacing.gap_m)

    def test_in_a_deck_that_uses_the_height_of_the_page_the_cards_fill_the_body(self) -> None:
        page = theme_from({"box_height": "page"})
        built = build({"type": "cards", "title": "A page", "cards": self.CARDS, "card_columns": 2,
                       "no_figure": "the cards alone"}, page)
        one, three = box_of(built, "One").rect, box_of(built, "Three").rect
        self.assertEqual(built.body.bottom, three.bottom)
        self.assertEqual(one.height, three.height)

    def test_a_table_under_cards_that_stand_alone_is_a_gap_below_them(self) -> None:
        built = build({"type": "cards", "title": "A page", "cards": self.CARDS, "no_figure": "the cards alone",
                       "table": TABLE})
        self.assertEqual(box_of(built, "Three").rect.bottom + DEFAULT.spacing.gap_m, of_kind(built, "table")[0].rect.top)

    def test_what_is_wrong_with_the_cards_is_said_as_before(self) -> None:
        for spec, said in (({"cards": None}, "give it some"), ({"cards": []}, "the list is empty"),
                           ({"cards": [["A", "a"]], "card_columns": 0}, "`card_columns` must be at least 1"),
                           ({"cards": [{"heading": "A", "rows": [{"cells": [{"text": "x"}]}]}]}, "rows")):
            with self.subTest(said):
                with self.assertRaises(PageTypeError) as stopped:
                    build({"type": "cards", "title": "A page", "figure": "wide.png", **spec}).build()
                self.assertIn(said, str(stopped.exception))


class AFiguresFrameIsItsCell(unittest.TestCase):
    """The frame a picture is made for (= `frames`) is the room its cell gives it, less its name, wherever it stands."""

    def test_a_picture_of_a_page_type_and_one_in_a_cell_have_the_same_frame(self) -> None:
        page = build({"type": "figure", "title": "A page", "figure": "wide.png"})
        cell = build({"type": "compose", "title": "A page", "rows": [{"cells": [{"figure": "wide.png"}]}]})
        self.assertEqual(of_kind(page, "figure")[0].frame, of_kind(cell, "figure")[0].frame)
        self.assertEqual(page.body, of_kind(cell, "figure")[0].frame)

    def test_the_name_under_a_picture_is_left_out_of_its_frame(self) -> None:
        plain = build({"type": "compose", "title": "A page", "rows": [{"cells": [{"figure": "dot.png"}]}]})
        named = build({"type": "compose", "title": "A page",
                       "rows": [{"cells": [{"figure": "dot.png", "caption": "What it shows"}]}]})
        self.assertEqual(plain.body, of_kind(plain, "figure")[0].frame)
        self.assertLess(of_kind(named, "figure")[0].frame.height, of_kind(plain, "figure")[0].frame.height)
        self.assertEqual(of_kind(plain, "figure")[0].frame.width, of_kind(named, "figure")[0].frame.width)


if __name__ == "__main__":
    unittest.main()
