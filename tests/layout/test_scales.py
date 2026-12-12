"""The value axis as a part: `Linear` and `Log` read what a manifest wrote, refuse what they cannot show, and answer for it.

⚠ **軸の違いは、軸の部品が答える。**組む所も書き出しも、軸が線形か対数かを聞かず、`place`・`base`・`cross_low`・
`number_format`・`inside` を聞く。新しい軸は class を 1 つ足して `SCALES` に載せるだけで入る。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from pptx_agent_maker.layout.parts.scales import (  # noqa: E402
    SCALES, Linear, Log, Measured, Scale, ScaleError, Value, scale_class)

CATEGORIES = ("A", "B", "C")


def measured(*series: tuple[str, tuple[float, ...]], callouts: bool = False, notes: bool = False) -> Measured:
    """Three categories, each series the numbers of one name (= series by series, the order a chart gives them)."""
    return Measured(CATEGORIES, tuple(name for name, _numbers in series),
                    tuple(Value(index, number, value) for number, (_name, numbers) in enumerate(series)
                          for index, value in enumerate(numbers)), callouts=callouts, notes=notes)


def refusal(scale: type[Scale], written: dict, kind: str, values: Measured) -> str:
    """The words a scale refuses with (= it is a failure if the scale was read)."""
    try:
        scale.read(written, kind, values, "chart")
    except ScaleError as refused:
        return str(refused)
    raise AssertionError("the scale was read")


FIVE = {"scale": {"from": 1, "to": 5, "step": 1}}
LOGGED = {"axis": "log", "ticks": [1, 10, 100]}


class TheScalesAreNamed(unittest.TestCase):
    def test_a_name_in_the_manifest_asks_for_its_scale(self) -> None:
        self.assertEqual({"linear": Linear, "log": Log}, SCALES)
        for name, scale in SCALES.items():
            with self.subTest(name):
                self.assertEqual(name, scale.NAME)
                self.assertIs(scale, scale_class({"axis": name}, "chart"))

    def test_the_keys_that_say_an_axis_ask_for_it_when_no_name_is_written(self) -> None:
        self.assertIs(Linear, scale_class(FIVE, "chart"))
        self.assertIs(Log, scale_class({"ticks": [1, 10]}, "chart"))
        self.assertIsNone(scale_class({"kind": "bar"}, "chart"))

    def test_a_name_that_is_not_a_scale_is_refused_with_the_names_there_are(self) -> None:
        for name in ("sqrt", 5):
            with self.subTest(name), self.assertRaises(ScaleError) as asked:
                scale_class({"axis": name}, "chart")
            self.assertIn('`axis = "linear"` or `axis = "log"`', str(asked.exception))
            self.assertIn(repr(name), str(asked.exception))


class ALinearScale(unittest.TestCase):
    def read(self, kind: str = "column", values: Measured | None = None, **keys) -> Linear:
        return Linear.read({**FIVE, **keys}, kind, values or measured(("n", (1, 3, 5))), "chart")

    def test_it_is_read_from_its_range(self) -> None:
        scale = self.read()
        self.assertEqual((1, 5, 1), (scale.low, scale.high, scale.step))

    def test_a_value_stands_where_it_falls_between_the_ends(self) -> None:
        scale = self.read()
        self.assertEqual([0, 0.5, 1], [scale.place(value) for value in (1, 3, 5)])

    def test_it_is_no_log_axis(self) -> None:
        scale = self.read()
        self.assertEqual((None, False, "", False), (scale.base, scale.cross_low(), scale.number_format(),
                                                    scale.inside(1)))

    def test_a_value_outside_the_range_is_refused_by_where_it_is(self) -> None:
        said = refusal(Linear, FIVE, "column", measured(("n", (1, 6, 5))))
        self.assertIn("B fall outside 1 to 5", said)
        said = refusal(Linear, FIVE, "column", measured(("2023", (1, 3, 5)), ("2024", (0, 3, 5))))
        self.assertIn("A (2024) fall outside", said)

    def test_a_stacked_column_is_refused_by_what_its_parts_add_up_to(self) -> None:
        said = refusal(Linear, {"scale": {"from": 0, "to": 10, "step": 5}}, "stacked",
                       measured(("n", (4, 6, 1)), ("m", (4, 6, 1))))
        self.assertIn("B fall outside", said)
        self.assertIn("a stacked column is read from 0", refusal(Linear, FIVE, "stacked", measured(("n", (2, 3, 4)))))

    def test_a_waterfall_takes_no_scale_and_a_kind_with_no_such_axis_is_named(self) -> None:
        self.assertIn("it takes no scale", refusal(Linear, FIVE, "waterfall", measured(("n", (1, 2, 3)))))
        self.assertIn("is for bar, column, line, stacked, radar, and this is a strip",
                      refusal(Linear, FIVE, "strip", measured(("n", (1, 2, 3)))))

    def test_a_range_that_is_not_one_is_refused(self) -> None:
        for scale, word in (({"from": 5, "to": 1, "step": 1}, "is below"),
                            ({"from": 1, "to": 5, "step": 3}, "whole steps"),
                            ({"from": 0, "to": 100, "step": 1}, "at most 20"),
                            ({"from": 1, "to": 5}, "needs `step`"),
                            ({"from": 1, "to": 5, "step": 1, "by": 2}, "does not take by"),
                            ({"from": 1, "to": True, "step": 1}, "a chart is drawn from numbers"),
                            ([1, 5], "not [1, 5]")):
            with self.subTest(scale=scale):
                self.assertIn(word, refusal(Linear, {"scale": scale}, "column", measured(("n", (1, 3, 5)))))

    def test_a_chart_whose_words_work_out_the_axis_takes_no_scale(self) -> None:
        self.assertIn("take the callouts or the scale off",
                      refusal(Linear, FIVE, "column", measured(("n", (1, 3, 5)), callouts=True)))
        self.assertIn("take the notes or the scale off",
                      refusal(Linear, FIVE, "bar", measured(("n", (1, 3, 5)), notes=True)))

    def test_ticks_are_for_a_log_axis_and_a_named_linear_axis_needs_its_range(self) -> None:
        said = refusal(Linear, {**FIVE, "axis": "linear", "ticks": [1, 10]}, "bar", measured(("n", (1, 3, 5))))
        self.assertIn('`axis = "log"`', said)
        self.assertIn("'linear'", said)
        self.assertIn("with `scale`", refusal(Linear, {"axis": "linear"}, "bar", measured(("n", (1, 3, 5)))))


class ALogScale(unittest.TestCase):
    def read(self, kind: str = "column", values: Measured | None = None, **keys) -> Log:
        return Log.read({**LOGGED, **keys}, kind, values or measured(("n", (3, 30, 90))), "chart")

    def test_it_is_read_from_its_ticks_and_the_ends_are_the_first_and_the_last(self) -> None:
        scale = self.read(ticks=[0.1, 1, 10, 100])
        self.assertEqual((0.1, 100, 10), (scale.low, scale.high, scale.step))

    def test_a_value_stands_by_its_power_of_ten(self) -> None:
        scale = self.read()
        self.assertEqual([0, 0.5, 1], [scale.place(value) for value in (1, 10, 100)])
        self.assertAlmostEqual(0.25, scale.place(10 ** 0.5))

    def test_it_is_written_as_base_ten_and_a_tick_that_starts_below_one_meets_the_other_axis_low(self) -> None:
        for ticks, cross in (([1, 10, 100], False), ([10, 100, 1000], False), ([0.1, 1, 10], True)):
            with self.subTest(ticks=ticks):
                scale = self.read(ticks=ticks, values=measured(("n", (max(ticks[0] * 2, 2),) * 3)))
                self.assertEqual((10, cross), (scale.base, scale.cross_low()))

    def test_its_numbers_are_thousands_apart_unless_it_starts_below_one(self) -> None:
        self.assertEqual("#,##0", self.read().number_format())
        self.assertEqual("General", self.read(ticks=[0.1, 1, 10], values=measured(("n", (3, 5, 9)))).number_format())

    def test_the_number_of_a_bar_of_one_goes_inside_its_end(self) -> None:
        scale = self.read(ticks=[0.1, 1, 10], values=measured(("n", (3, 5, 9))))
        self.assertEqual([True, True, False], [scale.inside(value) for value in (0.5, 1, 1.5)])

    def test_a_strip_may_have_a_point_at_either_end(self) -> None:
        scale = Log.read({"axis": "log", "ticks": [1, 10]}, "strip", measured(("n", (1, 10, 5))), "chart")
        self.assertEqual((1, 10), (scale.low, scale.high))

    def test_a_value_outside_the_ticks_or_at_zero_or_below_is_refused_by_where_it_is(self) -> None:
        for value in (0.5, 101, 0, -3):
            with self.subTest(value=value):
                said = refusal(Log, LOGGED, "column", measured(("2023", (3, 8, 5)), ("2024", (2, value, 6))))
                self.assertIn(f"B (2024) is {value:g}", said)
                self.assertIn("its last (100)", said)

    def test_a_bar_equal_to_the_first_tick_is_refused_with_the_way_out(self) -> None:
        said = refusal(Log, LOGGED, "bar", measured(("n", (3, 1, 5))))
        self.assertIn("B is 1", said)
        self.assertIn("no length", said)
        self.assertIn("power of ten lower", said)

    def test_a_value_below_one_is_refused_with_the_way_out_in_a_smaller_unit(self) -> None:
        said = refusal(Log, {"axis": "log", "ticks": [0.1, 1, 10]}, "bar", measured(("n", (3, 0.3, 5))))
        self.assertIn("smaller unit", said)

    def test_a_point_of_a_strip_outside_the_ticks_is_refused_by_its_row_and_its_series(self) -> None:
        said = refusal(Log, {"axis": "log", "ticks": [1, 10]}, "strip", measured(("n", (2, 20, 3))))
        self.assertIn("series 1 (n), row 'B': 20 falls outside the axis, 1 to 10", said)

    def test_ticks_that_are_not_every_power_of_ten_are_refused(self) -> None:
        for ticks in ([1, 3, 10], [1, 100], [10, 1], [0, 1, 10], [1], "1, 10", [1, "10"]):
            with self.subTest(ticks=ticks):
                self.assertIn("`ticks`", refusal(Log, {"axis": "log", "ticks": ticks}, "bar",
                                                 measured(("n", (3, 5, 9)))))

    def test_a_kind_that_has_no_log_axis_is_named(self) -> None:
        for kind in ("line", "stacked", "waterfall"):
            with self.subTest(kind):
                self.assertIn("bars and columns (bar, column)", refusal(Log, LOGGED, kind, measured(("n", (3, 5, 9)))))

    def test_it_needs_its_name_and_takes_no_scale_beside_its_ticks(self) -> None:
        values = measured(("n", (3, 5, 9)))
        self.assertIn("a chart with `axis` or `ticks` says what its axis is", refusal(Log, {"ticks": [1, 10]}, "bar", values))
        self.assertIn("a strip says what its axis is", refusal(Log, {"ticks": [1, 10]}, "strip", values))
        self.assertIn("take the `scale` off", refusal(Log, {**LOGGED, **FIVE}, "bar", values))
        self.assertIn("take the callouts or the `axis` off", refusal(Log, LOGGED, "bar", measured(("n", (3, 5, 9)), callouts=True)))


if __name__ == "__main__":
    unittest.main()
