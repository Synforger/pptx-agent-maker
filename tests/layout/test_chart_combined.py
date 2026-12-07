"""Columns and a line on one chart, and a second value axis: what is refused, and what is written out.

見張るのは 3 つ ― 書けない組み合わせが止まること (= 2 つの量はそれぞれの軸に名前を持つ)、書き出した XML を python-pptx で
読み直して群と系列と軸が数で合うこと (= 埋め込みの表は 1 つのまま)、主の軸の設定が第 2 の軸へ付かないこと。
"""

from __future__ import annotations

import re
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
from pptx_agent_maker.layout.types.bodies.chart.bands import LOWER_TOP, UPPER_BOTTOM, UPPER_TOP, fraction  # noqa: E402
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402
from support.pages import build  # noqa: E402

MONTHS = ["Jan", "Feb", "Mar"]
ORDERS = {"name": "Orders", "values": [120, 150, 135]}
RATE = {"name": "Rate", "values": [4.5, 3.8, 5.25], "kind": "line", "on": "y2", "unit": "%"}
COMBINED = {"kind": "column", "x": "Month", "y": "Orders (count)", "y2": "Rate (%)", "categories": MONTHS,
            "series": [ORDERS, RATE]}


def _said(written: dict) -> dict:
    """The keys written, without those set to None (= the test takes a key of `COMBINED` off by giving it None)."""
    return {key: [_said(item) for item in value] if key == "series" else value
            for key, value in written.items() if value is not None}


def a_chart(**keys) -> Chart:
    page = build({"type": "chart", "title": "A chart", "chart": _said({**COMBINED, **keys})})
    return next(e for e in page.build() if isinstance(e, Chart))


def refused(**keys) -> str:
    try:
        a_chart(**keys)
    except PageTypeError as stopped:
        return str(stopped)
    raise AssertionError("the chart was not refused")


def written(chart: Chart):
    """(the chart as python-pptx reads it back, its XML, every part's name) once written out."""
    with tempfile.TemporaryDirectory() as tmp:
        deck = new_deck()
        add_page(deck, [chart])
        saved = save(deck, Path(tmp) / "chart.pptx")
        read = next(shape for shape in Presentation(str(saved)).slides[0].shapes if shape.has_chart).chart
        with zipfile.ZipFile(saved) as archive:
            names = archive.namelist()
            xml = archive.read("ppt/charts/chart1.xml").decode("utf-8")
    return read, xml, names


class WhatIsDrawn(unittest.TestCase):
    def test_each_series_keeps_its_way_and_its_axis(self) -> None:
        chart = a_chart()
        self.assertEqual("column", chart.plot)
        self.assertEqual([("column", False), ("line", True)], [(series.kind, series.y2) for series in chart.series])
        self.assertEqual("Rate (%)", chart.y2_title)

    def test_the_numbers_of_each_axis_keep_their_own_places_and_unit(self) -> None:
        orders, rate = a_chart(unit=" pcs").series
        self.assertEqual('#,##0" pcs"', orders.number_format)
        self.assertEqual('#,##0.00"%"', rate.number_format)

    def test_a_series_unit_needs_no_second_axis(self) -> None:
        chart = a_chart(y2=None, series=[ORDERS, {"name": "Other", "values": [1, 2, 3], "unit": "k"}])
        self.assertEqual(["#,##0", '#,##0"k"'], [series.number_format for series in chart.series])

    def test_a_chart_drawn_one_way_is_as_before(self) -> None:
        chart = a_chart(y2=None, series=[ORDERS, {**ORDERS, "name": "Again", "kind": "column"}])
        self.assertEqual([("", False)] * 2, [(series.kind, series.y2) for series in chart.series])


class WhatIsRefused(unittest.TestCase):
    def test_columns_and_a_line_on_one_axis(self) -> None:
        said = refused(y2=None, series=[ORDERS, {**RATE, "on": None}])
        self.assertIn("put the line on the second axis", said)

    def test_a_column_on_the_second_axis(self) -> None:
        self.assertIn("only a line goes on the second axis",
                      refused(series=[{**ORDERS, "kind": "line"}, {**RATE, "kind": "column"}]))

    def test_a_second_axis_with_no_name(self) -> None:
        self.assertIn("the axis has no name", refused(y2=None))

    def test_a_name_for_a_second_axis_nobody_is_on(self) -> None:
        self.assertIn("no series is on it", refused(series=[ORDERS, {**RATE, "kind": "column", "on": None}]))

    def test_a_left_axis_with_no_name(self) -> None:
        self.assertIn("names both", refused(y=None))

    def test_every_series_on_the_second_axis(self) -> None:
        self.assertIn("every series is on the second axis",
                      refused(kind="line", series=[{**RATE, "kind": "line"}]))

    def test_anything_but_y2_in_on(self) -> None:
        self.assertIn("`on` is 'y2'", refused(series=[ORDERS, {**RATE, "on": "right"}]))

    def test_a_way_of_drawing_no_series_takes(self) -> None:
        self.assertIn("`kind` is column or line", refused(series=[ORDERS, {**RATE, "kind": "bar"}]))

    def test_a_kind_that_does_not_combine(self) -> None:
        self.assertIn("this is a bar", refused(kind="bar"))
        self.assertIn("this is a area", refused(kind="area"))

    def test_the_keys_that_cannot_say_which_axis(self) -> None:
        for key, value in (("scale", {"from": 0, "to": 200, "step": 50}), ("axis", "log"), ("ticks", [1, 10]),
                           ("callouts", [{"at": "Jan", "series": "Orders", "text": "x"}]), ("notes", ["a", "b", "c"])):
            with self.subTest(key):
                self.assertIn("cannot say which of the two value axes", refused(**{key: value}))

    def test_numbers_from_a_file(self) -> None:
        self.assertIn("a CSV has no place to say how a series is drawn", refused(data="numbers.csv"))


class EachAmountInItsBand(unittest.TestCase):
    """折れ線の数字が棒やその数字に重ならないよう、左の軸の系列は下の帯に、第 2 の軸の折れ線は上の帯に収まる。"""

    CASES = {
        "the corpus's columns and rate": {},
        "the corpus's two lines": {"kind": "line", "series": [{"name": "Users", "values": [42, 55, 61, 78], "kind": "line"},
                                                              {"name": "Revenue", "values": [9.8, 9.1, 10.4, 11.2],
                                                               "on": "y2"}],
                                    "categories": ["Q1", "Q2", "Q3", "Q4"]},
        "a flat line over tall columns": {"series": [{"name": "Big", "values": [9000, 9500, 10000]},
                                                     {**RATE, "values": [50, 50, 50]}]},
        "a rate far above zero": {"series": [ORDERS, {**RATE, "values": [96.1, 97.4, 98.9]}]},
        "columns below zero": {"series": [{"name": "Change", "values": [-30, 12, 45]}, RATE]},
    }

    def test_no_point_of_either_amount_crosses_the_line_between_the_bands(self) -> None:
        for name, keys in self.CASES.items():
            with self.subTest(name):
                chart = a_chart(**keys)
                bands = chart.bands
                for series in chart.series:
                    for value in series.values:
                        if series.y2:
                            height = fraction(value, bands.second_low, bands.second_high)
                            self.assertGreaterEqual(height, UPPER_BOTTOM - 1e-9, (series.name, value))
                            self.assertLessEqual(height, UPPER_TOP + 1e-9, (series.name, value))
                        else:
                            self.assertLessEqual(fraction(value, bands.low, bands.high), LOWER_TOP + 1e-9,
                                                 (series.name, value))
                self.assertLess(LOWER_TOP, UPPER_BOTTOM, "the bands leave room for the numbers on the columns")

    def test_each_axis_ends_on_a_tick(self) -> None:
        for name, keys in self.CASES.items():
            with self.subTest(name):
                bands = a_chart(**keys).bands
                for low, high, step in ((bands.low, bands.high, bands.step),
                                        (bands.second_low, bands.second_high, bands.second_step)):
                    ticks = (high - low) / step
                    self.assertAlmostEqual(ticks, round(ticks))
                    self.assertAlmostEqual(low / step, round(low / step))

    def test_a_chart_with_no_second_axis_is_left_to_the_drawing_side(self) -> None:
        self.assertIsNone(a_chart(y2=None, series=[ORDERS, {**ORDERS, "name": "Again"}]).bands)


class AsWrittenOut(unittest.TestCase):
    def setUp(self) -> None:
        self.read, self.xml, self.names = written(a_chart())

    def test_a_group_of_columns_and_a_group_of_lines(self) -> None:
        self.assertEqual(["BarPlot", "LinePlot"], [type(plot).__name__ for plot in self.read.plots])
        self.assertEqual([["Orders"], ["Rate"]], [[series.name for series in plot.series] for plot in self.read.plots])

    def test_two_value_axes_and_a_hidden_second_category_axis(self) -> None:
        self.assertEqual(2, self.xml.count("<c:valAx>"))
        self.assertEqual(2, self.xml.count("<c:catAx>"))
        second = re.findall(r"<c:catAx>.*?</c:catAx>", self.xml, re.S)[1]
        self.assertIn('<c:delete val="1"/>', second)
        right = re.findall(r"<c:valAx>.*?</c:valAx>", self.xml, re.S)[1]
        self.assertIn('<c:axPos val="r"/>', right)
        self.assertIn('<c:crosses val="max"/>', right)
        self.assertIn("Rate (%)", right)
        self.assertNotIn("<c:majorGridlines", right)

    def test_each_group_stands_on_its_own_axes(self) -> None:
        groups = re.findall(r"<c:(?:barChart|lineChart)>.*?</c:(?:barChart|lineChart)>", self.xml, re.S)
        axes = [re.findall(r'<c:axId val="(\d+)"/>', group) for group in groups]
        self.assertEqual(2, len({tuple(pair) for pair in axes}))
        declared = re.findall(r'<c:(?:catAx|valAx)>\s*<c:axId val="(\d+)"/>', self.xml)
        self.assertEqual(set(declared), {number for pair in axes for number in pair})

    def test_every_series_has_a_number_and_a_place_of_its_own(self) -> None:
        """⚠ `c:idx` か `c:order` が 2 つの群で重なると、PowerPoint が修復を言う。"""
        series = re.findall(r"<c:ser>.*?</c:ser>", self.xml, re.S)
        numbers = [re.search(r'<c:idx val="(\d+)"/>\s*<c:order val="(\d+)"/>', one).groups() for one in series]
        self.assertEqual([("0", "0"), ("1", "1")], numbers)

    def test_one_table_holds_every_series(self) -> None:
        self.assertEqual(1, len([name for name in self.names if name.startswith("ppt/embeddings/")]))
        self.assertIn("Sheet1!$B$1", self.xml)
        self.assertIn("Sheet1!$C$1", self.xml)

    def test_the_left_axis_stands_on_zero_and_the_right_shows_its_numbers(self) -> None:
        """⚠ python-pptx の `value_axis` は軸が 2 本あると 2 本目を返す。0 の下限と左の帯の上端は左の軸に付く。"""
        left, right = re.findall(r"<c:valAx>.*?</c:valAx>", self.xml, re.S)
        bands = a_chart().bands
        self.assertIn('<c:min val="0.0"/>', left)
        self.assertIn(f'<c:max val="{float(bands.high)}"/>', left)
        self.assertIn(f'<c:min val="{float(bands.second_low)}"/>', right)
        self.assertIn(f'<c:max val="{float(bands.second_high)}"/>', right)
        self.assertIn("Orders (count)", left)
        self.assertNotIn('<c:tickLblPos val="none"/>', right)
        self.assertIn('<c:tickLblPos val="none"/>', left)

    def test_a_line_carries_its_numbers_above_and_the_columns_at_their_ends(self) -> None:
        bars, line = re.findall(r"<c:(?:barChart|lineChart)>.*?</c:(?:barChart|lineChart)>", self.xml, re.S)
        self.assertIn('<c:dLblPos val="outEnd"/>', bars)
        self.assertIn('<c:dLblPos val="t"/>', line)
        self.assertIn(f'<a:srgbClr val="{DEFAULT.palette.accent}"/>', bars)
        self.assertIn(f'<a:srgbClr val="{DEFAULT.palette.muted}"/>', line)

    def test_the_line_is_drawn_over_the_columns_whatever_the_chart_kind(self) -> None:
        read, _xml, _names = written(a_chart(kind="line", series=[{**ORDERS, "kind": "column"}, RATE]))
        self.assertEqual(["BarPlot", "LinePlot"], [type(plot).__name__ for plot in read.plots])

    def test_a_right_axis_that_reaches_below_zero_prints_no_negative_tick(self) -> None:
        right = re.findall(r"<c:valAx>.*?</c:valAx>", self.xml, re.S)[1]
        self.assertLess(a_chart().bands.second_low, 0)
        self.assertIn('<c:numFmt formatCode="General;;0" sourceLinked="0"/>', right)

    def test_two_lines_on_two_axes(self) -> None:
        read, xml, _names = written(a_chart(kind="line", series=[{**ORDERS, "kind": "line"}, RATE]))
        self.assertEqual(["LinePlot", "LinePlot"], [type(plot).__name__ for plot in read.plots])
        self.assertEqual(2, xml.count("<c:valAx>"))


if __name__ == "__main__":
    unittest.main()
