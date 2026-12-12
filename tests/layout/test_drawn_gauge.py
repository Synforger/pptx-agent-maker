"""A gauge: a half-ring for each category, filled from the left up to its value between a smallest and a largest.

見張るのは、塗った弧の終わりの角度が宣言の値の位置に合うこと、輪の空いた所と塗った所の色、目立たせる 1 つだけが差し色なこと、
輪の両端の字と値の字の置き場、範囲の外の値・向きの逆の範囲・収まらない針が止まること。
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from support.drawn import PALETTE, PageFullError, drawn, refused  # noqa: E402

NAMES = ["On time", "Score", "Uptime"]
VALUES = [72, 88, 99.5]
GAUGE = {"kind": "gauge", "categories": NAMES, "series": [{"name": "Now", "values": VALUES}]}


def reached(filled, track) -> float:
    """How far round the dial the filled arc goes (= 0 to 1), read from the last point of its outer edge."""
    middle, base = track.rect.left + track.rect.width / 2, track.rect.bottom
    outer = filled.points[:len(filled.points) // 2]
    x, y = outer[-1]
    return 1 - math.atan2(base - y, x - middle) / math.pi


def dials(chart: dict = GAUGE):
    """(each dial's track, its filled arc or None, all words), the polygons coming two to a dial where one is filled."""
    polygons, words = drawn(chart)
    found, rest = [], list(polygons)
    for _ in chart["categories"]:
        track = rest.pop(0)
        filled = rest.pop(0) if rest and rest[0].colour != PALETTE.rule else None
        found.append((track, filled))
    return found, words


class TheArcIsTheValue(unittest.TestCase):

    def test_the_filled_arc_ends_where_the_value_stands_between_the_ends(self) -> None:
        found, _words = dials()
        for (track, filled), value in zip(found, VALUES):
            with self.subTest(value=value):
                self.assertAlmostEqual(value / 100, reached(filled, track), delta=0.005)

    def test_the_ends_are_the_ones_written(self) -> None:
        chart = GAUGE | {"min": -10, "max": 50, "series": [{"name": "N", "values": [-10, 20, 50]}]}
        found, _words = dials(chart)
        self.assertEqual([None, 0.5], [found[0][1], round(reached(found[1][1], found[1][0]), 3)])
        self.assertAlmostEqual(1.0, reached(found[2][1], found[2][0]), delta=0.005)

    def test_a_dial_at_its_smallest_has_only_the_track(self) -> None:
        found, _words = dials(GAUGE | {"series": [{"name": "N", "values": [0, 0, 0]}]})
        self.assertEqual([None] * 3, [filled for _track, filled in found])

    def test_the_track_is_a_half_ring_as_wide_as_twice_its_height(self) -> None:
        found, _words = dials()
        for track, _filled in found:
            self.assertAlmostEqual(2 * track.rect.height, track.rect.width, delta=3)

    def test_the_dials_are_of_one_size_and_stand_in_a_row(self) -> None:
        found, _words = dials()
        self.assertEqual(1, len({(t.rect.width, t.rect.height, t.rect.top) for t, _f in found}))
        lefts = [t.rect.left for t, _f in found]
        self.assertEqual(lefts[1] - lefts[0], lefts[2] - lefts[1])


class TheLook(unittest.TestCase):

    def test_the_track_is_the_rules_grey(self) -> None:
        found, _words = dials()
        self.assertEqual({PALETTE.rule}, {t.colour for t, _f in found})

    def test_the_one_named_is_in_the_accent_and_the_rest_in_the_muted_grey(self) -> None:
        found, _words = dials(GAUGE | {"highlight": "Score"})
        self.assertEqual([PALETTE.muted, PALETTE.accent, PALETTE.muted], [f.colour for _t, f in found])

    def test_without_a_highlight_the_first_dial_stands_out(self) -> None:
        found, _words = dials()
        self.assertEqual([PALETTE.accent, PALETTE.muted, PALETTE.muted], [f.colour for _t, f in found])

    def test_a_dial_that_does_not_stand_out_is_darker_than_the_track_so_its_value_shows(self) -> None:
        found, _words = dials()
        self.assertNotEqual(found[2][0].colour, found[2][1].colour)


class TheWords(unittest.TestCase):

    def test_the_figure_stands_in_the_hollow_with_all_four_corners_of_its_box_inside_it(self) -> None:
        found, words = dials()
        figures = [w for w in words if w.kind == "diagram_text" and w.text not in NAMES]
        self.assertEqual(["72.0", "88.0", "99.5"], [w.text for w in figures], "one set of decimal places for every dial")
        for (track, _f), figure in zip(found, figures):
            middle, base = track.rect.left + track.rect.width / 2, track.rect.bottom
            hollow = middle - track.points[-1][0]
            with self.subTest(figure=figure.text):
                self.assertLessEqual(figure.rect.bottom, base)
                for x in (figure.rect.left, figure.rect.right):
                    for y in (figure.rect.top, figure.rect.bottom):
                        self.assertLessEqual(math.hypot(x - middle, base - y), hollow + 3, f"corner {(x, y)} reaches the ring")
                self.assertAlmostEqual(middle, figure.rect.left + figure.rect.width / 2, delta=2)

    def test_the_name_stands_under_the_dial(self) -> None:
        found, words = dials()
        ends = [w for w in words if w.kind == "label"]
        for (track, _f), name in zip(found, [w for w in words if w.text in NAMES]):
            self.assertGreaterEqual(name.rect.top, track.rect.bottom)
            self.assertGreaterEqual(name.rect.top, max(end.rect.bottom for end in ends), "the name stands under the ends' figures")

    def test_the_figures_of_the_two_ends_stand_under_the_ends_of_the_ring(self) -> None:
        found, words = dials(GAUGE | {"unit": " %"})
        ends = [w for w in words if w.kind == "label"]
        self.assertEqual(["0 %", "100 %"] * 3, [w.text for w in ends])
        track = found[0][0]
        self.assertLess(abs(ends[0].rect.left + ends[0].rect.width / 2 - (track.rect.left + track.rect.width * 0.15)), track.rect.width * 0.1)
        self.assertGreaterEqual(ends[0].rect.top, track.rect.bottom)

    def test_the_ends_figures_are_the_ends_written(self) -> None:
        _found, words = dials(GAUGE | {"min": -10, "max": 1250.5, "series": [{"name": "N", "values": [0, 1, 2]}]})
        self.assertEqual(["-10", "1,250.5"] * 3, [w.text for w in words if w.kind == "label"])

    def test_without_labels_the_ends_are_not_written_but_the_value_is(self) -> None:
        _found, words = dials(GAUGE | {"labels": False})
        self.assertEqual([], [w for w in words if w.kind == "label"])
        self.assertIn("72.0", [w.text for w in words])


class WhatIsRefused(unittest.TestCase):

    def test_a_value_outside_the_ends(self) -> None:
        self.assertIn("Score", refused(GAUGE | {"series": [{"name": "N", "values": [10, 101, 20]}]}))

    def test_ends_the_wrong_way_round(self) -> None:
        self.assertIn("`min`", refused(GAUGE | {"min": 100, "max": 0}))

    def test_an_end_that_is_not_a_number(self) -> None:
        self.assertIn("`max`", refused(GAUGE | {"max": "high"}))

    def test_a_gauge_is_one_series(self) -> None:
        two = [{"name": "A", "values": VALUES}, {"name": "B", "values": VALUES}]
        self.assertIn("1 series", refused(GAUGE | {"series": two}))

    def test_a_highlight_names_a_dial(self) -> None:
        self.assertIn("Speed", refused(GAUGE | {"highlight": "Speed"}))

    def test_dials_too_many_for_the_room_stop_the_page(self) -> None:
        many = [f"Dial {n}" for n in range(14)]
        refused(GAUGE | {"categories": many, "series": [{"name": "N", "values": [50] * 14}]}, PageFullError)


if __name__ == "__main__":
    unittest.main()
