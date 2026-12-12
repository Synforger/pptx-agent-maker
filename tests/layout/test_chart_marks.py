"""What a chart of categories carries on its bars and lines: a histogram's bins, a target line, error bars and trendlines.

見張るのは 3 つ ― 数えた区間の数と、書けない書き方が止まること (= 読む側)、書き出した XML の要素の並び (= python-pptx に
口が無い誤差棒と近似線は、並びを違えると PowerPoint が修復を言う)、同じ名前の近似線を 1 つの表で持つこと。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from pptx import Presentation  # noqa: E402
from pptx.chart.data import CategoryChartData  # noqa: E402
from pptx.enum.chart import XL_CHART_TYPE  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Emu  # noqa: E402

from pptx_agent_maker import PageTypeError  # noqa: E402
from pptx_agent_maker.layout.types.bodies.chart.histogram import MOST_BINS, read_histogram  # noqa: E402
from pptx_agent_maker.layout.types.bodies.chart.overlays import (  # noqa: E402
    Target, check_targets, read_marks, read_percent, read_targets)
from pptx_agent_maker.layout.parts.scales import Linear  # noqa: E402
from pptx_agent_maker.write.pptx._chart_series import add_error_bars, add_trendline  # noqa: E402


def histogram(values, **keys):
    return read_histogram({"kind": "histogram", "series": [{"name": "Age", "values": values}], **keys}, "page")


def refused(call) -> str:
    try:
        call()
    except PageTypeError as stopped:
        return str(stopped)
    raise AssertionError("it was not refused")


class Histogram(unittest.TestCase):
    def test_every_number_is_counted_once(self) -> None:
        names, series = histogram([1, 2, 2, 3, 3, 3, 4, 4, 5, 10], bins=4)
        self.assertEqual(["1–3.25", "3.25–5.5", "5.5–7.75", "7.75–10"], names)
        self.assertEqual([("Age", (6, 3, 0, 1), "")], series)

    def test_the_highest_number_is_in_the_last_bin_and_a_boundary_is_in_the_bin_above(self) -> None:
        _names, series = histogram([0, 5, 10], bins=2)
        self.assertEqual((1, 2), series[0][1])

    def test_the_bins_default_to_the_square_root_of_the_count_rounded_up(self) -> None:
        names, _series = histogram(list(range(10)))
        self.assertEqual(4, len(names))

    def test_the_default_never_passes_the_most_bins(self) -> None:
        names, _series = histogram(list(range(2000)))
        self.assertEqual(MOST_BINS, len(names))

    def test_a_decimal_edge_keeps_the_places_the_numbers_were_written_in(self) -> None:
        names, _series = histogram([0, 0.1, 0.5, 1], bins=3)
        self.assertEqual(["0–0.333", "0.333–0.667", "0.667–1"], names)

    def test_bad_bins_numbers_and_series_are_refused(self) -> None:
        self.assertIn("`bins`", refused(lambda: histogram([1, 2, 3], bins=1)))
        self.assertIn("`bins`", refused(lambda: histogram([1, 2, 3], bins=True)))
        self.assertIn("every number is 4", refused(lambda: histogram([4, 4, 4])))
        self.assertIn("at least 2", refused(lambda: histogram([4])))
        self.assertIn("one series", refused(lambda: read_histogram({"kind": "histogram", "series": []}, "page")))
        self.assertIn("categories", refused(lambda: histogram([1, 2, 3], categories=["a"])))


class Targets(unittest.TestCase):
    def test_a_number_is_a_line_named_for_its_value_and_unit(self) -> None:
        self.assertEqual((Target(80, "80%"),), read_targets({"target": 80}, "column", "%", "page"))

    def test_a_written_name_is_kept(self) -> None:
        found = read_targets({"target": [{"value": 12.5, "name": "Goal"}, 20]}, "line", "", "page")
        self.assertEqual((Target(12.5, "Goal"), Target(20, "20")), found)

    def test_what_a_target_cannot_stand_with_is_refused(self) -> None:
        self.assertIn("bar", refused(lambda: read_targets({"target": 1}, "bar", "", "page")))
        self.assertIn("`callouts`", refused(lambda: read_targets({"target": 1, "callouts": []}, "column", "", "page")))
        self.assertIn("name", refused(lambda: read_targets({"target": [1, 1.0]}, "column", "", "page")))
        self.assertIn("value", refused(lambda: read_targets({"target": [{"name": "x"}]}, "column", "", "page")))

    def test_a_target_past_the_axis_is_refused(self) -> None:
        target = (Target(9, "9"),)
        self.assertIn("falls outside", refused(lambda: check_targets(target, Linear(0, 5, 1), "page")))
        check_targets(target, Linear(0, 10, 1), "page")
        check_targets(target, None, "page")


class Percent(unittest.TestCase):
    def test_only_a_stacked_chart_scales_to_100(self) -> None:
        self.assertTrue(read_percent({"percent": True}, "stacked", "page"))
        self.assertTrue(read_percent({"percent": True}, "stacked_area", "page"))
        self.assertFalse(read_percent({}, "column", "page"))
        self.assertFalse(read_percent({"percent": False}, "column", "page"))
        self.assertIn("stacked", refused(lambda: read_percent({"percent": True}, "column", "page")))
        self.assertIn("`scale`", refused(lambda: read_percent({"percent": True, "scale": {}}, "stacked", "page")))


class Marks(unittest.TestCase):
    def test_a_series_error_and_trend_are_read_series_by_series(self) -> None:
        written = {"series": [{"name": "A", "error": 2, "trend": "linear"}, {"name": "B"}]}
        self.assertEqual((((2,), ()), ("linear", "")), read_marks(written, "column", 3, "page"))

    def test_no_series_with_a_mark_reads_as_empty(self) -> None:
        self.assertEqual(((), ()), read_marks({"series": [{"name": "A"}]}, "column", 3, "page"))

    def test_what_cannot_carry_a_mark_is_refused(self) -> None:
        self.assertIn("one for each of the 3", refused(lambda: read_marks(
            {"series": [{"name": "A", "error": [1, 2]}]}, "column", 3, "page")))
        self.assertIn("not below 0", refused(lambda: read_marks(
            {"series": [{"name": "A", "error": -1}]}, "column", 3, "page")))
        self.assertIn("one of", refused(lambda: read_marks(
            {"series": [{"name": "A", "trend": "wavy"}]}, "column", 3, "page")))
        self.assertIn("this is a stacked", refused(lambda: read_marks(
            {"series": [{"name": "A", "error": 1}]}, "stacked", 3, "page")))
        self.assertIn("this is a bar", refused(lambda: read_marks(
            {"series": [{"name": "A", "trend": "linear"}]}, "bar", 3, "page")))
        self.assertIn("`data`", refused(lambda: read_marks(
            {"data": "x.csv", "series": [{"name": "A", "error": 1}]}, "column", 3, "page")))


def _series_elements(kind=XL_CHART_TYPE.COLUMN_CLUSTERED):
    """The `c:ser` elements of a chart python-pptx wrote (= the chart's slide is kept alive by the caller)."""
    data = CategoryChartData()
    data.categories = ["a", "b", "c"]
    data.add_series("A", [1, 2, 3])
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    chart = slide.shapes.add_chart(kind, Emu(0), Emu(0), Emu(4000000), Emu(3000000), data).chart
    return list(chart._chartSpace.iter(qn("c:ser")))


class WrittenXml(unittest.TestCase):
    def test_error_bars_stand_before_the_categories(self) -> None:
        (series,) = _series_elements()
        add_error_bars(series, (1.5,), "333333", plot="column")
        order = [child.tag.split("}")[1] for child in series]
        self.assertLess(order.index("errBars"), order.index("cat"))
        bars = series.find(qn("c:errBars"))
        self.assertEqual("y", bars.find(qn("c:errDir")).get("val"))
        self.assertEqual("fixedVal", bars.find(qn("c:errValType")).get("val"))
        self.assertEqual("1.5", bars.find(qn("c:val")).get("val"))

    def test_error_bars_of_each_point_are_a_literal_list_on_both_sides(self) -> None:
        (series,) = _series_elements()
        add_error_bars(series, (1, 2, 3), "333333", plot="column")
        bars = series.find(qn("c:errBars"))
        self.assertEqual("cust", bars.find(qn("c:errValType")).get("val"))
        for side in ("c:plus", "c:minus"):
            self.assertEqual(["1", "2", "3"], [v.text for v in bars.find(qn(side)).iter(qn("c:v"))])

    def test_a_bar_chart_writes_no_error_direction(self) -> None:
        (series,) = _series_elements(XL_CHART_TYPE.BAR_CLUSTERED)
        add_error_bars(series, (1,), "333333", plot="bar")
        self.assertIsNone(series.find(qn("c:errBars")).find(qn("c:errDir")))

    def test_the_trendline_stands_before_the_error_bars_whichever_is_added_first(self) -> None:
        for first in ("trend", "error"):
            (series,) = _series_elements()
            steps = {"trend": lambda: add_trendline(series, "poly", "333333"),
                     "error": lambda: add_error_bars(series, (1,), "333333", plot="column")}
            steps[first](), steps["error" if first == "trend" else "trend"]()
            order = [child.tag.split("}")[1] for child in series]
            self.assertLess(order.index("trendline"), order.index("errBars"), first)
            self.assertLess(order.index("errBars"), order.index("cat"), first)

    def test_a_polynomial_and_a_moving_average_say_their_size(self) -> None:
        (series,) = _series_elements()
        add_trendline(series, "poly", "333333")
        self.assertEqual("2", series.find(qn("c:trendline")).find(qn("c:order")).get("val"))
        (series,) = _series_elements()
        add_trendline(series, "movingAvg", "333333")
        self.assertEqual("2", series.find(qn("c:trendline")).find(qn("c:period")).get("val"))


if __name__ == "__main__":
    unittest.main()
