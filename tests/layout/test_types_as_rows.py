"""The page types written as compose rows: each type builds the page the rows it expands to would build, and keeps its keys.

見張るのは、型が `compose` の段への展開として登録されていること (= 描く道は `compose` の 1 本) と、展開した頁が型の
今までの頁と同じであること。型ごとの節が、その型の展開の決まり (= `board` は最初の空の段、など) を 1 つずつ固定する。
"""

from __future__ import annotations

import dataclasses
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


def unplaced(built):
    """What a page places, without the place of each element in the declaration (= a grid and its rows are one layout, written in two trees)."""
    return [dataclasses.replace(element, where="") for element in built.build()]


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

    def test_the_reading_takes_what_is_left_of_the_body_in_a_deck_that_sets_the_body_at_the_top(self) -> None:
        built = self.board(note="How to read")
        self.assertEqual(built.body.bottom, named(built, "How to read").rect.bottom)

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
        self.assertEqual(unplaced(written), unplaced(page))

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


class ARoadAsRows(unittest.TestCase):
    """`roadmap`: a row of arrowheads, each reaching into the next column, then what each stage delivers under it."""

    STAGES = [{"name": "Plan", "nodes": [["A", "a"], ["B", "b"]], "weight": 2}, {"name": "Build", "nodes": [["C", "c"]]},
              {"name": "Ship", "goal": True}]

    def road(self, theme=DEFAULT, **extra):
        return build({"type": "roadmap", "title": "A page", "no_figure": "the road alone", "stages": self.STAGES, **extra}, theme)

    def test_it_is_the_page_of_a_row_of_arrowheads_and_a_row_of_stacks(self) -> None:
        arrows = [{"chevron": {"name": "Plan", "first": True, "reach": "m"}, "weight": 2},
                  {"chevron": {"name": "Build", "reach": "m"}, "weight": 1}, {"chevron": {"name": "Ship", "goal": True}, "weight": 1}]
        stacks = [{"rows": [{"above": "s", "cells": [{"card": ["A", "a"]}]}, {"above": "s", "cells": [{"card": ["B", "b"]}]}],
                   "weight": 2},
                  {"rows": [{"above": "s", "cells": [{"card": ["C", "c"]}]}], "weight": 1}, {"text": "", "weight": 1}]
        written = build({"type": "compose", "title": "A page", "no_figure": "the road alone",
                         "rows": [{"gap": "m", "cells": arrows}, {"gap": "m", "above": "s", "cells": stacks}]})
        self.assertEqual(written.build(), self.road().build())

    def test_a_stage_of_twice_the_weight_is_twice_as_wide(self) -> None:
        built = self.road()
        plan, build_ = (box_of(built, heading).rect for heading in ("A", "C"))
        self.assertLess(abs(plan.width - 2 * build_.width), 3)

    def test_the_arrowheads_stand_in_one_row_as_tall_as_the_tallest_name(self) -> None:
        heights = {element.rect.height for element in self.road().build() if element.kind == "chevron"}
        self.assertEqual(1, len(heights))

    def test_a_road_of_arrowheads_alone_has_no_row_of_nodes(self) -> None:
        built = build({"type": "roadmap", "title": "A page", "no_figure": "x", "stages": [{"name": "One"}, {"name": "Two"}]})
        self.assertEqual(2, len(of_kind(built, "chevron")))
        self.assertEqual(built.body.top, min(element.rect.top for element in built.build() if element.kind == "chevron"))
        self.assertEqual(0, len(of_kind(built, "box")))

    def test_the_nodes_of_a_row_that_lines_up_stand_as_tall_as_the_tallest_of_the_row(self) -> None:
        stages = [{"name": "One", "nodes": [["A", "a " * 40], ["B", "b"]]}, {"name": "Two", "nodes": [["C", "c"], ["D", "d"]]}]
        built = build({"type": "roadmap", "title": "A page", "no_figure": "x", "align_rows": True, "stages": stages})
        self.assertEqual(box_of(built, "A").rect.height, box_of(built, "C").rect.height)
        self.assertEqual(box_of(built, "B").rect.top, box_of(built, "D").rect.top)

    def test_in_a_deck_that_uses_the_height_of_the_page_the_nodes_share_what_is_left(self) -> None:
        built = self.road(theme_from({"box_height": "page"}))
        self.assertEqual(built.body.bottom, box_of(built, "B").rect.bottom)
        aligned = self.road(theme_from({"box_height": "page"}), align_rows=True)
        self.assertEqual(aligned.body.bottom, box_of(aligned, "B").rect.bottom)

    def test_the_rows_that_line_up_stand_the_small_gap_apart(self) -> None:
        stages = [{"name": "One", "nodes": [["A", "a"], ["B", "b"]]}, {"name": "Two", "nodes": [["C", "c"], ["D", "d"]]}]
        built = build({"type": "roadmap", "title": "A page", "no_figure": "x", "align_rows": True, "stages": stages})
        self.assertEqual(DEFAULT.spacing.gap_s, box_of(built, "B").rect.top - box_of(built, "A").rect.bottom)

    def test_a_stage_with_no_node_keeps_the_width_its_weight_gives_it(self) -> None:
        wide = build({"type": "roadmap", "title": "A page", "no_figure": "x", "stages": [
            {"name": "One", "nodes": [["A", "a"]]}, {"name": "Two", "weight": 3}, {"name": "Three", "nodes": [["C", "c"]]}]})
        even = build({"type": "roadmap", "title": "A page", "no_figure": "x", "stages": [
            {"name": "One", "nodes": [["A", "a"]]}, {"name": "Two"}, {"name": "Three", "nodes": [["C", "c"]]}]})
        self.assertLess(box_of(wide, "A").rect.width, box_of(even, "A").rect.width)
        self.assertGreater(box_of(wide, "C").rect.left, box_of(even, "C").rect.left)

    def test_a_node_holds_words_and_an_icon_only(self) -> None:
        with self.assertRaises(PageTypeError) as stopped:
            build({"type": "roadmap", "title": "A page", "no_figure": "x", "stages": [
                {"name": "One", "nodes": [{"heading": "A", "rows": [{"cells": [{"text": "x"}]}]}]}, {"name": "Two"}]})
        self.assertIn("roadmap: stage 1, node 1", str(stopped.exception))


class AChartAFlowAndAnAgendaAsRows(unittest.TestCase):
    """`chart`: one chart cell; `flow`: rows (or a grid in a cell); `agenda`: one row of a list and the chapters."""

    CHART = {"kind": "column", "categories": ["a", "b"], "series": [{"name": "s", "values": [1, 2]}]}

    def test_a_chart_is_one_chart_in_a_row_that_takes_the_body(self) -> None:
        typed = build({"type": "chart", "title": "A page", "chart": self.CHART})
        written = build({"type": "compose", "title": "A page", "rows": [{"cells": [{"chart": self.CHART}]}]})
        self.assertEqual(written.build(), typed.build())

    def test_a_flow_that_runs_right_is_the_rows_of_its_names_nodes_and_what_is_settled(self) -> None:
        stages = [{"name": "In", "nodes": [["A", "a"]], "settled": "done"}, {"name": "Out", "nodes": [["B", "b"]]}]
        typed = build({"type": "flow", "title": "A page", "stages": stages, "no_figure": "the flow alone"})
        rows = [{"gap": "s", "cells": [{"text": "In", "role": "stage"}, {"text": "", "weight": 0.18},
                                       {"text": "Out", "role": "stage"}]},
                {"gap": "s", "above": "s", "cells": [
                    {"rows": [{"above": "s", "cells": [{"card": ["A", "a"], "fit": True}]}]},
                    {"text": "→", "role": "marker", "weight": 0.18},
                    {"rows": [{"above": "s", "cells": [{"card": ["B", "b"], "fit": True}]}]}]},
                {"gap": "s", "above": "s", "cells": [{"text": "done", "role": "remark"}, {"text": "", "weight": 0.18},
                                                     {"text": "", "role": "remark"}]}]
        written = build({"type": "compose", "title": "A page", "rows": rows, "no_figure": "the flow alone"})
        self.assertEqual(written.build(), typed.build())

    def test_an_agenda_is_one_row_of_a_list_and_its_chapters(self) -> None:
        typed = build({"type": "agenda", "title": "A page", "buckets": [["One", ["a"]], ["Two", []]], "highlight": 1})
        self.assertEqual(2, len(of_kind(typed, "box")))
        self.assertEqual(1, len(of_kind(typed, "points")))


if __name__ == "__main__":
    unittest.main()
