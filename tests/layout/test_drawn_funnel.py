"""A funnel: stages under one another, each as wide as its value; the names at the left, the figures and shares at the right.

見張るのは、各段の上辺の幅が宣言の値の比に合うこと、段の下辺が次の段の上辺と継ぎ目なく続くこと、目立たせる 1 つだけが差し色なこと、
図が前の段より広い値・基準の無い値・収まらない段を止めること。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from support.drawn import PALETTE, PageFullError, drawn, refused  # noqa: E402

from pptx_agent_maker import DEFAULT  # noqa: E402

STAGES = ["Visits", "Sign-ups", "Trials", "Paying", "Renewed"]
VALUES = [12000, 4800, 2100, 840, 610]
FUNNEL = {"kind": "funnel", "categories": STAGES, "series": [{"name": "People", "values": VALUES}]}


def top_width(polygon) -> int:
    (left, _), (right, _) = polygon.points[0], polygon.points[1]
    return right - left


def bottom_width(polygon) -> int:
    (right, _), (left, _) = polygon.points[2], polygon.points[3]
    return right - left


class TheStagesAreTheValues(unittest.TestCase):

    def test_each_stage_is_as_wide_as_its_value_against_the_first(self) -> None:
        stages, _words = drawn(FUNNEL)
        for stage, value in zip(stages, VALUES):
            with self.subTest(value=value):
                self.assertAlmostEqual(value / VALUES[0], top_width(stage) / top_width(stages[0]), delta=0.001)

    def test_a_stage_ends_as_wide_as_the_next_one_begins(self) -> None:
        stages, _words = drawn(FUNNEL)
        for above, below in zip(stages, stages[1:]):
            self.assertAlmostEqual(bottom_width(above), top_width(below), delta=2)
            self.assertEqual(above.rect.bottom, below.rect.top)

    def test_the_last_stage_is_a_rectangle(self) -> None:
        stages, _words = drawn(FUNNEL)
        self.assertEqual(top_width(stages[-1]), bottom_width(stages[-1]))

    def test_the_stages_stand_on_one_middle_line(self) -> None:
        stages, _words = drawn(FUNNEL)
        middles = {stage.rect.left * 2 + stage.rect.width for stage in stages}
        self.assertLessEqual(max(middles) - min(middles), 4)

    def test_the_first_stage_fills_the_room_between_the_names_and_the_figures(self) -> None:
        stages, words = drawn(FUNNEL)
        names = [w for w in words if w.text in STAGES]
        figures = [w for w in words if w.text[0].isdigit()]
        gap = DEFAULT.spacing.gap_m
        left, right = names[0].rect.right + gap, figures[0].rect.left - gap
        self.assertAlmostEqual(right - left, top_width(stages[0]), delta=2)
        self.assertAlmostEqual((left + right) / 2, stages[0].rect.left + stages[0].rect.width / 2, delta=2)

    def test_a_stage_of_nothing_is_not_drawn_but_keeps_its_name(self) -> None:
        stages, words = drawn(FUNNEL | {"series": [{"name": "P", "values": [100, 50, 0, 0, 0]}]})
        self.assertEqual(2, len(stages), "the stage above the zeroes narrows to a point; the zeroes have no shape")
        self.assertIn("Renewed", [w.text for w in words])


class TheWordsAndTheColours(unittest.TestCase):

    def test_the_figures_stand_at_the_right_with_each_stages_share_of_the_first(self) -> None:
        _stages, words = drawn(FUNNEL)
        self.assertEqual(["12,000", "4,800 (40%)", "2,100 (18%)", "840 (7%)", "610 (5%)"],
                         [w.text for w in words if w.text[0].isdigit()])

    def test_the_names_stand_at_the_left_of_their_stage(self) -> None:
        stages, words = drawn(FUNNEL)
        named = [w for w in words if w.text in STAGES]
        self.assertEqual(STAGES, [w.text for w in named])
        for stage, name in zip(stages, named):
            self.assertLess(name.rect.right, stage.rect.left + stage.rect.width)
            self.assertEqual((stage.rect.top, stage.rect.height), (name.rect.top, name.rect.height))

    def test_without_labels_no_figure_is_written(self) -> None:
        _stages, words = drawn(FUNNEL | {"labels": False})
        self.assertEqual(STAGES, [w.text for w in words])

    def test_the_unit_follows_each_figure(self) -> None:
        _stages, words = drawn(FUNNEL | {"unit": " people"})
        self.assertIn("4,800 people (40%)", [w.text for w in words])

    def test_the_one_named_stands_in_the_accent_and_the_rest_are_grey(self) -> None:
        stages, _words = drawn(FUNNEL | {"highlight": "Paying"})
        self.assertEqual(["Paying"], [name for name, stage in zip(STAGES, stages) if stage.colour == PALETTE.accent])

    def test_without_a_highlight_the_first_stage_stands_out(self) -> None:
        stages, _words = drawn(FUNNEL)
        self.assertEqual(PALETTE.accent, stages[0].colour)


class WhatIsRefused(unittest.TestCase):

    def test_a_stage_larger_than_the_one_above_it(self) -> None:
        self.assertIn("Trials", refused(FUNNEL | {"series": [{"name": "P", "values": [100, 40, 60, 20, 10]}]}))

    def test_a_first_stage_of_nothing_is_no_whole(self) -> None:
        self.assertIn("first stage", refused(FUNNEL | {"series": [{"name": "P", "values": [0, 0, 0, 0, 0]}]}))

    def test_a_stage_below_nothing(self) -> None:
        self.assertIn("below 0", refused(FUNNEL | {"series": [{"name": "P", "values": [100, 40, 20, 10, -1]}]}))

    def test_a_funnel_is_one_series(self) -> None:
        two = [{"name": "A", "values": VALUES}, {"name": "B", "values": VALUES}]
        self.assertIn("1 series", refused(FUNNEL | {"series": two}))

    def test_a_highlight_names_a_stage(self) -> None:
        self.assertIn("Paid", refused(FUNNEL | {"highlight": "Paid"}))

    def test_stages_too_many_for_their_names_stop_the_page(self) -> None:
        many = [f"Stage number {n}" for n in range(40)]
        refused(FUNNEL | {"categories": many, "series": [{"name": "P", "values": list(range(40, 0, -1))}]}, PageFullError)


if __name__ == "__main__":
    unittest.main()
