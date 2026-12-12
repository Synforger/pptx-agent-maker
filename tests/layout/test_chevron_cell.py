"""The arrowhead in a cell (= `chevron`): the road of `roadmap`, set cell by cell, and what it refuses.

見張るのは 3 つ ― 矢羽根が道のりの型 (`roadmap`) と同じ矢羽根を置くこと、先が隣のマスへ伸びる長さ (= `reach`) が
書いた通りになること、書き間違いを止めること。
"""

from __future__ import annotations

import itertools
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import build  # noqa: E402

from pptx_agent_maker.layout.parts.elements import Bar  # noqa: E402
from pptx_agent_maker.layout.tokens import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402

NO_FIGURE = "a road of arrowheads alone"
#: 名前を入れるマスが、隣の幅 4 の何分の 1 を取るか (= 折り返しの数が変わる幅を、どれかが踏む)
SHARES = (1, 2, 3, 4, 5)
NAMES = ["Early | 0.4", "Late | 0.5", "Next | 0.6", "Then | 1.0"]


def arrows(page) -> list[Bar]:
    return [e for e in page.build() if isinstance(e, Bar) and e.kind == "chevron"]


def road(*cells, **more):
    """A page of one row of arrowheads (= the cells as written)."""
    return build({"type": "compose", "title": "A road", "no_figure": NO_FIGURE, "rows": [{"cells": list(cells)}], **more})


def head(name, **more):
    return {"chevron": {"name": name, **more}}


def stage_road(names=NAMES, **last):
    """The cells of a road: the first flat, the ones between reaching on, the last one the goal."""
    cells = [head(name, first=index == 0, reach=True) for index, name in enumerate(names[:-1])]
    return [*cells, head(names[-1], goal=True, **last)]


class AsTheRoadmapDrawsThem(unittest.TestCase):
    """The same arrowheads `roadmap` sets, to the EMU and to the colour."""

    def roadmap(self, stages):
        return build({"type": "roadmap", "title": "A road", "no_figure": NO_FIGURE, "stages": stages})

    def test_a_road_of_cells_is_the_arrowheads_of_a_roadmap(self):
        stages = [{"name": name} for name in NAMES[:-1]] + [{"name": NAMES[-1], "goal": True}]
        self.assertEqual(arrows(self.roadmap(stages)), arrows(road(*stage_road())))

    def test_so_it_is_when_a_name_breaks_and_an_icon_stands_in_front(self):
        long = "a stage whose name runs long enough to break over a second line"
        stages = [{"name": long, "icon": "dot.png"}, {"name": "Two", "tone": "good"}, {"name": "Three", "goal": True}]
        cells = [head(long, first=True, reach=True, icon="dot.png"), head("Two", reach=True, tone="good"),
                 head("Three", goal=True)]
        self.assertEqual(arrows(self.roadmap(stages)), arrows(road(*cells)))

    def test_a_weight_widens_a_stage_as_it_does_in_the_roadmap(self):
        stages = [{"name": "One", "weight": 3}, {"name": "Two"}, {"name": "Three", "goal": True}]
        cells = [{**head("One", first=True, reach=True), "weight": 3}, head("Two", reach=True), head("Three", goal=True)]
        self.assertEqual(arrows(self.roadmap(stages)), arrows(road(*cells)))

    def test_the_first_is_flat_on_the_left_and_the_rest_are_notched(self):
        self.assertEqual(["home", "chevron", "chevron", "chevron"], [a.shape for a in arrows(road(*stage_road()))])

    def test_the_goal_is_deep_and_its_name_a_size_larger(self):
        goal = arrows(road(*stage_road()))[-1]
        self.assertEqual((DEFAULT.palette.accent, DEFAULT.type.heading), (goal.fill, goal.size))
        self.assertEqual(DEFAULT.type.stage, arrows(road(*stage_road()))[0].size)

    def test_every_arrowhead_of_a_row_grows_to_the_tallest_name(self):
        long = "a stage whose name runs long enough to break over a second line"
        heights = {a.rect.height for a in arrows(road(*stage_road([long, "Two", "Three"])))}
        self.assertEqual(1, len(heights))
        self.assertGreater(heights.pop(), 2 * DEFAULT.type.stage)


class TheRoomForTheName(unittest.TestCase):
    """The height of the row is what the name needs in the room the drawn arrowhead gives it (= less its notch and tip)."""

    def test_the_row_is_as_tall_as_the_name_breaks_in_the_arrowhead_that_is_drawn(self):
        spacing, sizes = DEFAULT.spacing, DEFAULT.type
        for first in (True, False):
            cut = spacing.chevron_point // 2 if first else 2 * spacing.chevron_point
            for share, length in itertools.product(SHARES, range(2, 36)):
                name = "word " * length
                with self.subTest(first=first, share=share, length=length):
                    page = road({**head(name, first=first, reach=True), "weight": share}, {**head("x"), "weight": 4})
                    drawn = arrows(page)[0]
                    room = drawn.rect.width - cut - 2 * spacing.bar_pad_x
                    self.assertEqual(DEFAULT.wrapped_height(name, room, sizes.stage, bold=True) + 2 * spacing.bar_pad_y,
                                     drawn.rect.height)

    def test_an_icon_takes_a_line_of_its_room_from_the_name(self):
        spacing, sizes = DEFAULT.spacing, DEFAULT.type
        for share, length in itertools.product(SHARES, range(2, 36)):
            name = "word " * length
            with self.subTest(share=share, length=length):
                drawn = arrows(road({**head(name, icon="dot.png"), "weight": share}, {**head("x"), "weight": 4}))[0]
                room = drawn.rect.width - 2 * spacing.chevron_point - 2 * spacing.bar_pad_x
                room -= DEFAULT.line_height(sizes.stage) + spacing.gap_s
                self.assertEqual(DEFAULT.wrapped_height(name, room, sizes.stage, bold=True) + 2 * spacing.bar_pad_y,
                                 drawn.rect.height)


class WhereTheTipEnds(unittest.TestCase):
    """`reach` says how far an arrowhead runs on over what stands between its cell and the next."""

    def tips(self, reach):
        built = road(head("One", first=True, **reach), head("Two"))
        return arrows(built)[0].rect

    def test_without_reach_the_arrowhead_ends_with_its_cell(self):
        built = road(head("One"), head("Two"))
        first, second = arrows(built)
        self.assertEqual(second.rect.left - DEFAULT.spacing.gap_x, first.rect.right)

    def test_true_runs_on_by_the_gap_between_the_cells_to_the_head_of_the_next(self):
        built = road(head("One", reach=True), head("Two"))
        first, second = arrows(built)
        self.assertEqual(second.rect.left, first.rect.right)

    def test_a_named_gap_runs_on_by_that_gap(self):
        plain = self.tips({}).width
        for name in ("s", "m", "l"):
            self.assertEqual(getattr(DEFAULT.spacing, f"gap_{name}"), self.tips({"reach": name}).width - plain, name)

    def test_the_cell_keeps_its_own_width_whatever_the_tip_does(self):
        """隣のマスの幅は、先が伸びても変わらない。"""
        with_reach = arrows(road(head("One", reach=True), head("Two")))[1].rect
        without = arrows(road(head("One"), head("Two")))[1].rect
        self.assertEqual(without, with_reach)


class WhatItRefuses(unittest.TestCase):
    def refused(self, cell, words):
        with self.assertRaises(PageTypeError) as raised:
            road(cell, head("Two")).build()
        self.assertIn(words, str(raised.exception))

    def test_an_arrowhead_with_no_name(self):
        self.refused({"chevron": {"first": True}}, "has no `name`")

    def test_a_key_nobody_reads(self):
        self.refused(head("One", colour="red"), "does not take colour")

    def test_a_shape_that_is_not_true_or_false(self):
        self.refused(head("One", first="yes"), "`first` is true or false")
        self.refused(head("One", goal=1), "`goal` is true or false")

    def test_a_reach_that_names_no_gap(self):
        self.refused(head("One", reach="xl"), "`reach` is true")

    def test_a_goal_that_runs_on(self):
        self.refused(head("One", goal=True, reach=True), "the goal is where the road ends")

    def test_a_tone_nobody_named(self):
        self.refused(head("One", tone="mauve"), "tone 'mauve'")

    def test_a_cell_that_holds_an_arrowhead_and_something_else(self):
        self.refused({**head("One"), "text": "also words"}, "one part per cell")


if __name__ == "__main__":
    unittest.main()
