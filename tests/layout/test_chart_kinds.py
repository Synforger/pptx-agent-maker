"""The kinds PowerPoint's own charts add (= radar, bubble, histogram) and what a chart of categories can carry (= 100%, error, trend, target).

見張るのは 3 つ ― 書けない書き方が止まること、組んだ頁の要素 (= 描き方・系列・軸) が書いた通りであること、書き出した XML
(= python-pptx で読み直せる並びで、種類と要素が合う) が書いた通りであること。
"""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from pptx import Presentation  # noqa: E402

from pptx_agent_maker import DEFAULT, PageTypeError  # noqa: E402
from pptx_agent_maker.layout.parts.elements import Chart  # noqa: E402
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402
from support.pages import build  # noqa: E402

MONTHS = ["Jan", "Feb", "Mar"]
ORDERS = {"name": "Orders", "values": [120, 150, 135]}
COLUMN = {"kind": "column", "x": "Month", "y": "Orders (count)", "categories": MONTHS, "series": [ORDERS]}
STACKED = {"kind": "stacked", "x": "Month", "y": "Share", "categories": MONTHS,
           "series": [{"name": "A", "values": [1, 2, 3], "tone": "accent"}, {"name": "B", "values": [3, 2, 1]}]}
RADAR = {"kind": "radar", "categories": ["a", "b", "c", "d"],
         "series": [{"name": "Ours", "values": [4, 3, 5, 2]}, {"name": "Theirs", "values": [2, 5, 3, 4]}]}
BUBBLE = {"kind": "bubble", "x": "Hours", "y": "Score",
          "series": [{"name": "A", "points": [[1, 2, 10], [2, 3, 40]]}, {"name": "B", "points": [[3, 1, 20]]}]}
HISTOGRAM = {"kind": "histogram", "x": "Age", "y": "People", "bins": 3,
             "series": [{"name": "People", "values": [1, 2, 2, 3, 4, 5, 9]}]}


def a_chart(written: dict, **keys) -> Chart:
    page = build({"type": "chart", "title": "A chart", "chart": {**written, **keys}})
    return next(e for e in page.build() if isinstance(e, Chart))


def refused(written: dict, **keys) -> str:
    try:
        a_chart(written, **keys)
    except PageTypeError as stopped:
        return str(stopped)
    raise AssertionError("the chart was not refused")


def xml_of(chart: Chart) -> str:
    """The chart part of a deck holding this one chart, as written (= and read back by python-pptx without a stop)."""
    with tempfile.TemporaryDirectory() as tmp:
        deck = new_deck()
        add_page(deck, [chart])
        saved = save(deck, Path(tmp) / "chart.pptx")
        assert any(shape.has_chart for shape in Presentation(str(saved)).slides[0].shapes)
        with zipfile.ZipFile(saved) as archive:
            return archive.read("ppt/charts/chart1.xml").decode("utf-8")


class ARadar(unittest.TestCase):
    def test_it_draws_its_rings_and_prints_no_numbers_unless_told(self) -> None:
        chart = a_chart(RADAR)
        self.assertEqual(("radar", True), (chart.plot, chart.axis))
        self.assertEqual(["", ""], [series.number_format for series in chart.series])
        printed = a_chart(RADAR, labels=True)
        self.assertEqual(["#,##0", "#,##0"], [series.number_format for series in printed.series])
        self.assertTrue(printed.axis)

    def test_it_is_written_as_a_radar_with_rings_and_a_centre_at_zero(self) -> None:
        xml = xml_of(a_chart(RADAR))
        self.assertIn("<c:radarChart>", xml)
        self.assertIn('<c:radarStyle val="marker"/>', xml)
        self.assertIn("<c:majorGridlines>", xml)
        self.assertIn('<c:min val="0.0"/>', xml)

    def test_a_range_is_written_on_the_rings(self) -> None:
        xml = xml_of(a_chart(RADAR, scale={"from": 0, "to": 5, "step": 1}))
        for mark in ('<c:max val="5.0"/>', '<c:min val="0.0"/>', '<c:majorUnit val="1.0"/>'):
            self.assertIn(mark, xml)

    def test_what_a_radar_does_not_take_is_refused(self) -> None:
        self.assertIn("does not take", refused(RADAR, y="Score"))
        self.assertIn("does not take", refused(RADAR, callouts=[{"at": "a", "series": "Ours", "text": "x"}]))
        self.assertIn("make no shape", refused(RADAR, categories=["a", "b"],
                                               series=[{"name": "Ours", "values": [1, 2]}]))


class ABubbleChart(unittest.TestCase):
    def test_each_series_keeps_its_points_and_their_sizes(self) -> None:
        chart = a_chart(BUBBLE)
        self.assertEqual(("bubble", True), (chart.plot, chart.legend))
        first, second = chart.series
        self.assertEqual(((1, 2), (2, 3), (10, 40)), (first.xs, first.values, first.sizes))
        self.assertEqual(((3,), (1,), (20,)), (second.xs, second.values, second.sizes))
        self.assertEqual(("Hours", "Score"), (chart.x_title, chart.y_title))

    def test_it_is_written_translucent_at_the_scale_the_tool_chose(self) -> None:
        xml = xml_of(a_chart(BUBBLE))
        self.assertIn("<c:bubbleChart>", xml)
        self.assertIn('<c:bubbleScale val="50"/>', xml)
        self.assertEqual(2, xml.count('<a:alpha val="70000"/>'))
        for number in ("10", "40", "20"):
            self.assertIn(f"<c:v>{number}</c:v>", xml)

    def test_what_a_bubble_cannot_say_is_refused(self) -> None:
        self.assertIn("does not take data", refused(BUBBLE, data="x.csv"))
        self.assertIn("[x, y, size]", refused(BUBBLE, series=[{"name": "A", "points": [[1, 2]]}]))
        self.assertIn("[x, y, size]", refused(BUBBLE, series=[{"name": "A", "points": [[1, 2, 3, "named"]]}]))
        self.assertIn("above 0", refused(BUBBLE, series=[{"name": "A", "points": [[1, 2, 0]]}]))
        self.assertIn("`x`", refused({key: value for key, value in BUBBLE.items() if key != "x"}))


class AHistogram(unittest.TestCase):
    def test_the_bins_are_the_categories_and_the_counts_the_column(self) -> None:
        chart = a_chart(HISTOGRAM)
        self.assertEqual("histogram", chart.plot)
        self.assertEqual(("1–3.67", "3.67–6.33", "6.33–9"), chart.categories)
        self.assertEqual(((4, 2, 1),), tuple(series.values for series in chart.series))

    def test_the_columns_touch_with_the_paper_between_them(self) -> None:
        chart = a_chart(HISTOGRAM)
        self.assertEqual(DEFAULT.palette.paper, chart.series[0].outline)
        xml = xml_of(chart)
        self.assertIn('<c:gapWidth val="0"/>', xml)
        self.assertIn("<c:barChart>", xml)

    def test_the_bins_not_written_are_the_square_root_rounded_up(self) -> None:
        chart = a_chart({**HISTOGRAM, "bins": None, "series": [{"name": "P", "values": list(range(10))}]})
        self.assertEqual(4, len(chart.categories))

    def test_what_a_histogram_does_not_take_is_refused(self) -> None:
        self.assertIn("does not take", refused(HISTOGRAM, categories=["a"]))
        self.assertIn("does not take", refused(HISTOGRAM, highlight="People"))
        self.assertIn("`bins`", refused(HISTOGRAM, bins=1))


class AStackScaledTo100(unittest.TestCase):
    def test_the_axis_is_shown_in_percent_whatever_the_numbers(self) -> None:
        chart = a_chart(STACKED, percent=True)
        self.assertEqual((True, True), (chart.percent, chart.axis))
        xml = xml_of(chart)
        self.assertIn('<c:grouping val="percentStacked"/>', xml)
        self.assertIn('formatCode="0%"', xml)

    def test_a_stacked_area_is_scaled_too(self) -> None:
        xml = xml_of(a_chart({**STACKED, "kind": "stacked_area"}, percent=True))
        self.assertIn("<c:areaChart>", xml)
        self.assertIn('<c:grouping val="percentStacked"/>', xml)
        self.assertIn('formatCode="0%"', xml)

    def test_without_percent_nothing_changes(self) -> None:
        self.assertFalse(a_chart(STACKED).percent)
        self.assertIn('<c:grouping val="stacked"/>', xml_of(a_chart(STACKED)))

    def test_it_is_refused_where_it_means_nothing(self) -> None:
        self.assertIn("stacked", refused(COLUMN, percent=True))
        self.assertIn("`scale`", refused(STACKED, percent=True, scale={"from": 0, "to": 9, "step": 1}))
        self.assertIn("true or false", refused(STACKED, percent="yes"))


class ErrorBarsAndATrend(unittest.TestCase):
    def test_a_series_carries_the_error_and_the_trend_it_wrote(self) -> None:
        series = a_chart(COLUMN, series=[{**ORDERS, "error": [5, 8, 12], "trend": "polynomial"}]).series[0]
        self.assertEqual(((5, 8, 12), "poly"), (series.error, series.trend))

    def test_they_are_written_in_the_order_a_series_holds_them(self) -> None:
        xml = xml_of(a_chart(COLUMN, series=[{**ORDERS, "error": 10, "trend": "linear"}]))
        self.assertLess(xml.index("<c:trendline>"), xml.index("<c:errBars>"))
        self.assertLess(xml.index("<c:errBars>"), xml.index("<c:cat>"))
        self.assertIn('<c:trendlineType val="linear"/>', xml)
        self.assertIn('<c:val val="10"/>', xml)

    def test_a_series_that_wrote_neither_has_neither(self) -> None:
        xml = xml_of(a_chart(COLUMN))
        self.assertNotIn("errBars", xml)
        self.assertNotIn("trendline", xml)

    def test_the_numbers_of_bars_with_error_bars_stand_at_the_foot(self) -> None:
        plain = xml_of(a_chart(COLUMN))
        barred = xml_of(a_chart(COLUMN, series=[{**ORDERS, "error": 10}]))
        self.assertIn('<c:dLblPos val="outEnd"/>', plain)
        self.assertIn('<c:dLblPos val="inBase"/>', barred)

    def test_a_trend_brings_the_legend_to_name_its_line(self) -> None:
        self.assertFalse(a_chart(COLUMN).legend)
        self.assertTrue(a_chart(COLUMN, series=[{**ORDERS, "trend": "linear"}]).legend)

    def test_the_kinds_that_cannot_carry_them_are_refused(self) -> None:
        self.assertIn("this is a stacked", refused(STACKED, series=[{**STACKED["series"][0], "error": 1}]))
        self.assertIn("this is a bar", refused({**COLUMN, "kind": "bar"}, series=[{**ORDERS, "trend": "linear"}]))
        self.assertIn("one for each of the 3", refused(COLUMN, series=[{**ORDERS, "error": [1, 2]}]))


class ATargetLine(unittest.TestCase):
    def test_it_is_a_dashed_line_series_named_for_the_legend(self) -> None:
        chart = a_chart(COLUMN, target=[{"value": 140, "name": "Goal"}])
        self.assertTrue(chart.legend)
        goal = chart.series[-1]
        self.assertEqual(("Goal", (140, 140, 140), "line", True, ""),
                         (goal.name, goal.values, goal.kind, goal.target, goal.number_format))

    def test_it_is_written_as_a_line_over_the_columns_on_the_same_axes(self) -> None:
        xml = xml_of(a_chart(COLUMN, target=140))
        self.assertLess(xml.index("<c:barChart>"), xml.index("<c:lineChart>"))
        self.assertIn('<a:prstDash val="dash"/>', xml)
        self.assertIn('<c:symbol val="none"/>', xml)
        self.assertEqual(2, xml.count("<c:valAx>") + xml.count("<c:catAx>"))

    def test_it_stands_over_an_area_and_a_stack_too(self) -> None:
        for kind in ("area", "stacked_area", "stacked"):
            with self.subTest(kind=kind):
                xml = xml_of(a_chart({**STACKED, "kind": kind}, target=4))
                self.assertLess(xml.index("<c:areaChart>" if "area" in kind else "<c:barChart>"),
                                xml.index("<c:lineChart>"))
                self.assertEqual(2, xml.count("<c:valAx>") + xml.count("<c:catAx>"))

    def test_a_number_is_named_for_its_value_and_unit(self) -> None:
        self.assertEqual("140 pcs", a_chart(COLUMN, target=140, unit=" pcs").series[-1].name)

    def test_what_a_target_cannot_stand_with_is_refused(self) -> None:
        self.assertIn("upright", refused({**COLUMN, "kind": "bar"}, target=1))
        both = {**COLUMN, "y2": "Rate (%)", "series": [ORDERS, {"name": "Rate", "values": [4, 5, 6], "kind": "line",
                                                                  "on": "y2"}]}
        self.assertIn("`target` is a line on the one value axis", refused(both, target=1))
        self.assertIn("`callouts`", refused(COLUMN, target=1, callouts=[{"at": "Jan", "text": "x"}]))
        self.assertIn("falls outside", refused(COLUMN, target=250, scale={"from": 0, "to": 200, "step": 50}))


if __name__ == "__main__":
    unittest.main()
