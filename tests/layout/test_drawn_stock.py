"""A stock chart: a candle for each period, its body from the opening to the closing price and its wick from the low to the high, over a value axis.

見張るのは、実体とひげの縦の位置が、値の軸の目盛りの線と同じ尺度で宣言の数に合うこと、終値が始値以上の期と下の期の色 (= `good`・`bad`) と
その凡例、数の順と範囲の誤り・系列の数の誤り・収まらない名前が止まること。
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

DAYS = ["Mon", "Tue", "Wed", "Thu"]
OPEN = [100, 108, 112, 104]
HIGH = [110, 115, 118, 112]
LOW = [96, 105, 103, 98]
CLOSE = [108, 112, 105, 110]
STOCK = {"kind": "stock", "categories": DAYS,
         "series": [{"name": "Open", "values": OPEN}, {"name": "High", "values": HIGH},
                    {"name": "Low", "values": LOW}, {"name": "Close", "values": CLOSE}]}
S = DEFAULT.spacing


class Candles:
    """A built stock chart, read as a person would: the value of a height, and the wick and the body of each period."""

    def __init__(self, chart: dict = STOCK) -> None:
        self.polygons, self.words = drawn(chart)
        self.axis = [p for p in self.polygons if p.rect.height == S.hairline and p.colour == PALETTE.rule]
        rest = self.polygons[len(self.axis):]
        count = len(chart["categories"])
        self.candles = [rest[index * 2:(index + 1) * 2] for index in range(count)]
        self.key = rest[count * 2:]
        self.ticks = [w for w in self.words if w.kind == "label" and w.align == "right"]
        self.values = [float(w.text) for w in self.ticks]
        self.low = self.axis[0].rect.top + self.axis[0].rect.height / 2
        self.high = self.axis[-1].rect.top + self.axis[-1].rect.height / 2

    def y(self, value: float) -> float:
        return self.low + (value - self.values[0]) / (self.values[-1] - self.values[0]) * (self.high - self.low)


class TheCandlesStandOnTheAxis(unittest.TestCase):

    def test_there_is_a_line_and_a_number_at_each_round_tick_and_the_axis_holds_every_price(self) -> None:
        candles = Candles()
        self.assertEqual(len(candles.axis), len(candles.ticks))
        self.assertGreater(candles.values[0], 0, "the axis starts near the prices, not at 0")
        self.assertLessEqual(candles.values[0], min(LOW))
        self.assertGreaterEqual(candles.values[-1], max(HIGH))

    def test_a_wick_runs_from_the_low_to_the_high(self) -> None:
        candles = Candles()
        for index, (high, low) in enumerate(zip(HIGH, LOW)):
            wick = candles.candles[index][0]
            with self.subTest(day=DAYS[index]):
                self.assertAlmostEqual(candles.y(high), wick.rect.top, delta=2)
                self.assertAlmostEqual(candles.y(low), wick.rect.bottom, delta=2)

    def test_a_body_runs_between_the_opening_and_the_closing_price(self) -> None:
        candles = Candles()
        for index, (opening, closing) in enumerate(zip(OPEN, CLOSE)):
            body = candles.candles[index][1]
            with self.subTest(day=DAYS[index]):
                self.assertAlmostEqual(candles.y(max(opening, closing)), body.rect.top, delta=2)
                self.assertAlmostEqual(candles.y(min(opening, closing)), body.rect.bottom, delta=2)

    def test_the_wick_and_the_body_stand_on_one_middle_line(self) -> None:
        candles = Candles()
        for wick, body in candles.candles:
            self.assertAlmostEqual(wick.rect.left + wick.rect.width / 2, body.rect.left + body.rect.width / 2, delta=1)

    def test_a_day_whose_four_prices_are_one_is_still_drawn_with_a_wick_and_a_body(self) -> None:
        same = STOCK | {"series": [{"name": n, "values": [100, 108, 112, 104]} for n in ("Open", "High", "Low", "Close")]}
        wick, body = Candles(same).candles[0]
        self.assertGreater(wick.rect.height, 0)
        self.assertGreater(body.rect.height, 0)

    def test_a_body_that_has_no_height_is_still_drawn(self) -> None:
        flat = STOCK | {"series": [{"name": "Open", "values": OPEN}, *STOCK["series"][1:3], {"name": "Close", "values": OPEN}]}
        body = Candles(flat).candles[0][1]
        self.assertGreater(body.rect.height, 0)


class TheColoursAndTheKey(unittest.TestCase):

    def test_a_period_that_closed_at_or_above_its_opening_is_good_and_one_below_is_bad(self) -> None:
        candles = Candles()
        self.assertEqual([PALETTE.good, PALETTE.good, PALETTE.bad, PALETTE.good], [body.colour for _wick, body in candles.candles])

    def test_a_period_that_closed_where_it_opened_counts_as_up(self) -> None:
        flat = STOCK | {"series": [{"name": "Open", "values": OPEN}, *STOCK["series"][1:3], {"name": "Close", "values": OPEN}]}
        self.assertEqual({PALETTE.good}, {body.colour for _wick, body in Candles(flat).candles})

    def test_the_wicks_are_the_muted_grey(self) -> None:
        self.assertEqual({PALETTE.muted}, {wick.colour for wick, _body in Candles().candles})

    def test_the_key_names_the_two_colours_by_the_series_compared(self) -> None:
        candles = Candles()
        self.assertEqual([PALETTE.good, PALETTE.bad], [k.colour for k in candles.key])
        self.assertEqual(["Close ≥ Open", "Close < Open"], [w.text for w in candles.words if w.text.startswith("Close")])

    def test_a_series_name_with_a_line_break_is_a_single_line_in_the_key(self) -> None:
        named = STOCK | {"series": [{"name": "Open\nprice", "values": OPEN}, *STOCK["series"][1:3],
                                    {"name": "Close\nprice", "values": CLOSE}]}
        self.assertEqual(["Close price ≥ Open price", "Close price < Open price"],
                         [w.text for w in Candles(named).words if w.text.startswith("Close")])

    def test_the_names_stand_under_the_plot_in_their_slots(self) -> None:
        candles = Candles()
        names = [w for w in candles.words if w.text in DAYS]
        self.assertEqual(DAYS, [w.text for w in names])
        for (wick, _body), name in zip(candles.candles, names):
            self.assertAlmostEqual(wick.rect.left + wick.rect.width / 2, name.rect.left + name.rect.width / 2, delta=1)
            self.assertGreater(name.rect.top, candles.low)


class WhatIsRefused(unittest.TestCase):

    def test_a_period_whose_closing_price_is_above_its_high(self) -> None:
        series = [{"name": "Open", "values": OPEN}, {"name": "High", "values": HIGH}, {"name": "Low", "values": LOW},
                  {"name": "Close", "values": [108, 112, 105, 120]}]
        self.assertIn("'Thu'", refused(STOCK | {"series": series}))

    def test_a_period_whose_opening_price_is_below_its_low(self) -> None:
        series = [{"name": "Open", "values": [90, 108, 112, 104]}, *STOCK["series"][1:]]
        self.assertIn("'Mon'", refused(STOCK | {"series": series}))

    def test_a_period_whose_opening_price_is_above_its_high(self) -> None:
        series = [{"name": "Open", "values": [130, 108, 112, 104]}, *STOCK["series"][1:]]
        self.assertIn("'Mon'", refused(STOCK | {"series": series}))

    def test_a_period_whose_closing_price_is_below_its_low(self) -> None:
        series = [*STOCK["series"][:3], {"name": "Close", "values": [108, 112, 105, 90]}]
        self.assertIn("'Thu'", refused(STOCK | {"series": series}))

    def test_four_series_and_no_other_number(self) -> None:
        self.assertIn("4 series", refused(STOCK | {"series": STOCK["series"][:3]}))

    def test_a_stock_chart_has_no_highlight_and_no_labels(self) -> None:
        self.assertIn("highlight", refused(STOCK | {"highlight": "Mon"}))
        self.assertIn("labels", refused(STOCK | {"labels": True}))

    def test_a_series_does_not_carry_a_colour_of_its_own(self) -> None:
        series = [STOCK["series"][0] | {"tone": "good"}, *STOCK["series"][1:]]
        self.assertIn("tone", refused(STOCK | {"series": series}))

    def test_periods_too_many_for_their_names_stop_the_page(self) -> None:
        many = [f"Period number {n}" for n in range(30)]
        series = [{"name": n, "values": [v] * 30} for n, v in (("Open", 5), ("High", 9), ("Low", 1), ("Close", 6))]
        refused(STOCK | {"categories": many, "series": series}, PageFullError)


if __name__ == "__main__":
    unittest.main()
