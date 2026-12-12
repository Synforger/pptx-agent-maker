"""A box plot: a box from the first to the third quartile, a line at the median and whiskers to the extremes, over a value axis.

見張るのは、箱・中央値の線・ひげの先の縦の位置が、値の軸の目盛りの線と同じ尺度で宣言の数に合うこと、目立たせる 1 つだけが差し色なこと、
中央値の数字と軸の数字、数の順の逆・系列の数の誤り・収まらない名前や数字が止まること。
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

GROUPS = ["A", "B", "C"]
FIVE = [("min", [2, 10, 30]), ("q1", [10, 20, 40]), ("median", [15, 28, 55]), ("q3", [22, 40, 70]), ("max", [30, 60, 90])]
BOX = {"kind": "boxplot", "categories": GROUPS, "series": [{"name": n, "values": v} for n, v in FIVE]}
S = DEFAULT.spacing
#: the axis of `BOX`: its numbers run 2 to 90, so the ticks stand 0 to 100 by 20
TICKS = [0, 20, 40, 60, 80, 100]


class Plot:
    """A built box plot, read as a person would read it: the value of a height, and the parts of each category."""

    def __init__(self, chart: dict = BOX) -> None:
        self.chart = chart
        self.polygons, self.words = drawn(chart)
        self.axis = [p for p in self.polygons if p.rect.height == S.hairline and p.colour == PALETTE.rule]
        rest = self.polygons[len(self.axis):]
        count = len(chart["categories"])
        size = len(rest) // count
        self.groups = [rest[index * size:(index + 1) * size] for index in range(count)]
        self.low, self.high = self._at(self.axis[0]), self._at(self.axis[-1])

    @staticmethod
    def _at(line) -> float:
        return line.rect.top + line.rect.height / 2

    def y(self, value: float) -> float:
        """Where a value stands on the page, by the lowest and the highest tick of the axis."""
        return self.low + (value - TICKS[0]) / (TICKS[-1] - TICKS[0]) * (self.high - self.low)

    def parts(self, index: int):
        """(the box, the median line, the whiskers, the caps) of a category."""
        group = self.groups[index]
        median = next(p for p in group if p.rect.height == DEFAULT.strong_line)
        box = next(p for p in group if p is not median and p.rect.width > 2 * S.arrow_line and p.rect.height != S.arrow_line)
        whiskers = [p for p in group if p.rect.width == S.arrow_line]
        caps = [p for p in group if p.rect.height == S.arrow_line and p.rect.width > S.arrow_line]
        return box, median, whiskers, caps


class TheBoxesStandOnTheAxis(unittest.TestCase):

    def test_there_is_a_faint_line_and_a_number_at_each_tick(self) -> None:
        plot = Plot()
        self.assertEqual(len(TICKS), len(plot.axis))
        ticks = [w for w in plot.words if w.kind == "label" and w.align == "right"]
        self.assertEqual([str(tick) for tick in TICKS], [w.text for w in ticks])
        for line, tick in zip(plot.axis, ticks):
            self.assertAlmostEqual(plot._at(line), tick.rect.top + tick.rect.height / 2, delta=2)

    def test_a_box_runs_from_its_first_to_its_third_quartile(self) -> None:
        plot = Plot()
        for index, (first, third) in enumerate(zip(FIVE[1][1], FIVE[3][1])):
            box = plot.parts(index)[0]
            with self.subTest(category=GROUPS[index]):
                self.assertAlmostEqual(plot.y(third), box.rect.top, delta=2)
                self.assertAlmostEqual(plot.y(first), box.rect.bottom, delta=2)

    def test_the_median_line_stands_at_the_median(self) -> None:
        plot = Plot()
        for index, value in enumerate(FIVE[2][1]):
            median = plot.parts(index)[1]
            with self.subTest(category=GROUPS[index]):
                self.assertAlmostEqual(plot.y(value), median.rect.top + median.rect.height / 2, delta=2)
                self.assertEqual(plot.parts(index)[0].rect.width, median.rect.width)

    def test_the_whiskers_reach_the_smallest_and_the_largest(self) -> None:
        plot = Plot()
        for index, (least, most) in enumerate(zip(FIVE[0][1], FIVE[4][1])):
            _box, _median, whiskers, caps = plot.parts(index)
            with self.subTest(category=GROUPS[index]):
                self.assertEqual(2, len(whiskers))
                self.assertAlmostEqual(plot.y(most), min(w.rect.top for w in whiskers), delta=2)
                self.assertAlmostEqual(plot.y(least), max(w.rect.bottom for w in whiskers), delta=2)
                self.assertEqual({round(plot.y(most)), round(plot.y(least))},
                                 {round(c.rect.top + c.rect.height / 2) for c in caps})

    def test_the_whiskers_and_the_box_stand_on_one_middle_line(self) -> None:
        plot = Plot()
        for index in range(len(GROUPS)):
            box, _median, whiskers, caps = plot.parts(index)
            middle = box.rect.left + box.rect.width / 2
            for part in [*whiskers, *caps]:
                self.assertAlmostEqual(middle, part.rect.left + part.rect.width / 2, delta=1)

    def test_a_whisker_that_has_no_length_is_not_drawn_but_its_cap_is(self) -> None:
        flat = BOX | {"series": [{"name": n, "values": v if n != "min" else FIVE[1][1]} for n, v in FIVE]}
        _box, _median, whiskers, caps = Plot(flat).parts(0)
        self.assertEqual((1, 2), (len(whiskers), len(caps)))

    def test_a_box_of_no_height_is_still_drawn(self) -> None:
        squeezed = BOX | {"series": [{"name": n, "values": FIVE[2][1] if n in ("q1", "q3") else v} for n, v in FIVE]}
        box = Plot(squeezed).parts(0)[0]
        self.assertGreater(box.rect.height, 0)

    def test_the_categories_stand_in_slots_of_one_width_with_their_names_below(self) -> None:
        plot = Plot()
        names = [w for w in plot.words if w.text in GROUPS]
        self.assertEqual(GROUPS, [w.text for w in names])
        for index, name in enumerate(names):
            box = plot.parts(index)[0]
            self.assertAlmostEqual(box.rect.left + box.rect.width / 2, name.rect.left + name.rect.width / 2, delta=1)
            self.assertGreater(name.rect.top, plot.low)


class TheLookAndTheWords(unittest.TestCase):

    def test_the_one_named_stands_in_the_accent_and_the_rest_in_the_rules_grey(self) -> None:
        plot = Plot(BOX | {"highlight": "B"})
        self.assertEqual([PALETTE.rule, PALETTE.accent, PALETTE.rule], [plot.parts(i)[0].colour for i in range(3)])

    def test_without_a_highlight_no_box_stands_out(self) -> None:
        plot = Plot()
        self.assertEqual({PALETTE.rule}, {plot.parts(i)[0].colour for i in range(3)})

    def test_the_median_line_is_the_colour_that_reads_on_its_box(self) -> None:
        plot = Plot(BOX | {"highlight": "B"})
        for index in range(3):
            box, median, _w, _c = plot.parts(index)
            self.assertEqual(PALETTE.words_on(box.colour, DEFAULT.type.body), median.colour)

    def test_each_median_is_written_beside_its_box_with_the_unit(self) -> None:
        plot = Plot(BOX | {"unit": " d"})
        beside = [w for w in plot.words if w.kind == "label" and w.align == "left"]
        self.assertEqual(["15 d", "28 d", "55 d"], [w.text for w in beside])
        for index, word in enumerate(beside):
            box, median, _w, _c = plot.parts(index)
            self.assertGreaterEqual(word.rect.left, box.rect.right)
            self.assertAlmostEqual(median.rect.top + median.rect.height / 2, word.rect.top + word.rect.height / 2, delta=2)

    def test_without_labels_no_median_is_written(self) -> None:
        plot = Plot(BOX | {"labels": False})
        self.assertEqual([], [w for w in plot.words if w.kind == "label" and w.align == "left"])


class WhatIsRefused(unittest.TestCase):

    def test_a_category_whose_numbers_do_not_go_up(self) -> None:
        wrong = [{"name": n, "values": v if n != "median" else [15, 5, 55]} for n, v in FIVE]
        said = refused(BOX | {"series": wrong})
        self.assertIn("'B'", said)
        self.assertIn("from the smallest to the largest", said)

    def test_five_series_and_no_other_number(self) -> None:
        self.assertIn("5 series", refused(BOX | {"series": BOX["series"][:4]}))

    def test_a_highlight_names_a_category(self) -> None:
        self.assertIn("Z", refused(BOX | {"highlight": "Z"}))

    def test_a_series_does_not_carry_a_colour_of_its_own(self) -> None:
        series = [BOX["series"][0] | {"tone": "good"}, *BOX["series"][1:]]
        self.assertIn("tone", refused(BOX | {"series": series}))

    def test_categories_too_many_for_their_names_stop_the_page(self) -> None:
        many = [f"A group named long {n}" for n in range(12)]
        series = [{"name": n, "values": [v[0]] * 12} for n, v in FIVE]
        said = refused(BOX | {"categories": many, "series": series, "labels": False}, PageFullError)
        self.assertIn("A group named long", said)

    def test_a_median_with_no_room_beside_its_box_stops_the_page(self) -> None:
        many = [f"G{n}" for n in range(14)]
        series = [{"name": n, "values": [v[0] * 1000.5] * 14} for n, v in FIVE]
        said = refused(BOX | {"categories": many, "series": series}, PageFullError)
        self.assertIn("labels = false", said)


if __name__ == "__main__":
    unittest.main()
