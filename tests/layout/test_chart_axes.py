"""The axes of a chart of categories: their names, where the names of the categories stand below zero, and a log value axis.

⚠ **軸が何の数かを言わないグラフは読めない。**横の軸の名前は `x`、縦の軸の名前は `y` (= 点のグラフと同じ鍵と
同じ意味。横棒は値の軸が横)。値の数字を棒に付けて値の軸を隠したグラフでも、名前だけは出る。

⚠ **負の値を持つグラフは、項目の名前を軸の外側の端に置く。**既定の置き場は値の軸の 0 の所で、負の棒と、その先に
付く数字が名前に重なった。

⚠ **項目ごとの数が 1 桁から 4 桁に広がる比べは、値の軸を対数にする** (= `axis = "log"` と `ticks`。点の列と同じ
書き方)。対数の軸に 0 は無いので、棒は軸のいちばん小さい目盛りから立つ。
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from pptx_agent_maker import DEFAULT, Page, PageFullError, PageTypeError  # noqa: E402
from pptx_agent_maker.layout import types  # noqa: E402
from pptx_agent_maker.layout.geometry import Rect  # noqa: E402
from pptx_agent_maker.layout.parts.elements import Chart  # noqa: E402
from pptx_agent_maker.layout.types.bodies.chart import place_chart  # noqa: E402
from support.pages import build  # noqa: E402
from layout.test_chart import QUARTERS, NORTH, a_chart, written  # noqa: E402

S, LINE = DEFAULT.spacing, DEFAULT.line_height()
#: 頼み主の再現 (= 1 列目が項目、2 列目が差。正と負が混ざる)
DIFFERENCES = {"name": "AP", "values": [0.0013, -0.0063, -0.0008, 0.002]}


def axis(xml: str, tag: str) -> str:
    """One axis of a chart's XML (= `c:catAx` or `c:valAx`)."""
    return re.search(rf"<c:{tag}>.*?</c:{tag}>", xml, re.S).group(0)


def title_of(xml: str, tag: str) -> str | None:
    """The words of an axis's name, or None when it has none."""
    found = re.search(r"<c:title>.*?</c:title>", axis(xml, tag), re.S)
    return "".join(re.findall(r"<a:t>(.*?)</a:t>", found.group(0))) if found else None


def inner(chart: Chart) -> tuple[float, float, float, float]:
    """The plot's area in EMU, from the fractions the chart is pinned to."""
    x, y, w, h = chart.pinned.inner
    frame = chart.frame
    return (frame.left + x * frame.width, frame.top + y * frame.height, w * frame.width, h * frame.height)


class BelowZero(unittest.TestCase):
    def test_the_names_of_the_categories_stand_at_the_outer_end_when_a_value_is_below_zero(self) -> None:
        for kind in ("bar", "column", "line", "stacked"):
            with self.subTest(kind):
                category = axis(written(a_chart(kind, series=(DIFFERENCES,)))[0], "catAx")
                self.assertIn('<c:tickLblPos val="low"/>', category)

    def test_with_no_value_below_zero_the_names_stand_where_they_always_did(self) -> None:
        for kind in ("bar", "column", "line", "stacked"):
            with self.subTest(kind):
                category = axis(written(a_chart(kind))[0], "catAx")
                self.assertNotIn('val="low"', category)

    def test_the_line_at_zero_is_still_drawn_and_the_numbers_stay_at_the_end_of_their_bars(self) -> None:
        xml = written(a_chart("bar", series=(DIFFERENCES,)))[0]
        self.assertIn(f'<a:srgbClr val="{DEFAULT.palette.rule}"/>', axis(xml, "catAx"))
        self.assertIn('<c:dLblPos val="outEnd"/>', xml)

    def test_a_waterfall_that_hangs_below_the_ground_puts_its_names_at_the_foot(self) -> None:
        chart = a_chart("waterfall", series=({"name": "Change", "values": [-5, -3, 2, -6]},), totals=["Q4"])
        self.assertIn('<c:tickLblPos val="low"/>', axis(written(chart)[0], "catAx"))


class NamedAxes(unittest.TestCase):
    def test_x_names_the_axis_across_and_y_the_axis_up(self) -> None:
        column = written(a_chart("column", x="Quarter", y="Sales (units)"))[0]
        self.assertEqual(("Quarter", "Sales (units)"), (title_of(column, "catAx"), title_of(column, "valAx")))
        bar = written(a_chart("bar", x="Sales (units)", y="Quarter"))[0]
        self.assertEqual(("Quarter", "Sales (units)"), (title_of(bar, "catAx"), title_of(bar, "valAx")),
                         "on a bar chart the value axis runs across")

    def test_left_unsaid_an_axis_has_no_name(self) -> None:
        xml = written(a_chart())[0]
        self.assertIsNone(title_of(xml, "catAx"))
        self.assertIsNone(title_of(xml, "valAx"))

    def test_with_the_numbers_on_the_bars_the_value_axis_stays_for_its_name_and_prints_no_number(self) -> None:
        value = axis(written(a_chart(y="Sales (units)"))[0], "valAx")
        self.assertIn('<c:delete val="0"/>', value)
        self.assertIn('<c:tickLblPos val="none"/>', value)
        self.assertRegex(axis(written(a_chart(x="Quarter"))[0], "valAx"), r'<c:delete(/>| val="1"/>)',
                         "a name on the other axis does not bring the value axis back")

    def test_with_the_numbers_on_the_axis_it_prints_them_beside_its_name(self) -> None:
        value = axis(written(a_chart(y="Sales (units)", labels=False))[0], "valAx")
        self.assertIn('<c:delete val="0"/>', value)
        self.assertNotIn('<c:tickLblPos val="none"/>', value)

    def test_the_name_is_set_like_the_other_words_of_the_chart(self) -> None:
        name = re.search(r"<c:title>.*?</c:title>", axis(written(a_chart(y="Sales"))[0], "valAx"), re.S).group(0)
        for said in (f'sz="{round(DEFAULT.type.body * 100)}"', 'b="0"', f'<a:srgbClr val="{DEFAULT.palette.ink}"/>',
                     f'typeface="{DEFAULT.type.family}"'):
            self.assertIn(said, name, said)

    def test_a_name_that_says_nothing_is_refused(self) -> None:
        for name in ("", "  ", 3, True):
            with self.subTest(name=name), self.assertRaises(PageTypeError) as refused:
                build({"type": "chart", "title": "t",
                       "chart": {"kind": "column", "categories": QUARTERS, "series": [NORTH], "y": name}})
            self.assertIn("`y` is the name of the vertical axis", str(refused.exception))


class RoomForTheNames(unittest.TestCase):
    """A chart whose plot the toolkit holds (= callouts, notes) keeps a line under it and a line beside it for the names."""

    CALLOUT = [{"at": "Q3", "text": "the new product"}]

    def test_the_name_across_takes_a_line_under_the_plot(self) -> None:
        plain, named = (a_chart(callouts=self.CALLOUT, **keys) for keys in ({}, {"x": "Quarter"}))
        self.assertAlmostEqual(inner(plain)[1] + inner(plain)[3] - LINE - S.gap_s, inner(named)[1] + inner(named)[3],
                               delta=1)

    def test_the_name_up_takes_a_line_beside_the_plot(self) -> None:
        plain, named = (a_chart(callouts=self.CALLOUT, **keys) for keys in ({}, {"y": "Sales"}))
        self.assertAlmostEqual(inner(plain)[0] + LINE + S.gap_s, inner(named)[0], delta=1)

    def test_on_a_bar_chart_the_name_up_stands_left_of_the_names_of_the_bars(self) -> None:
        notes = {"notes": ["one", "", "three", ""]}
        plain, named = (a_chart("bar", **notes, **keys) for keys in ({}, {"y": "Quarter"}))
        self.assertAlmostEqual(inner(plain)[0] + LINE + S.gap_s, inner(named)[0], delta=1)
        below = a_chart("bar", **notes, x="Sales")
        self.assertAlmostEqual(inner(plain)[1] + inner(plain)[3] - LINE - S.gap_s, inner(below)[1] + inner(below)[3],
                               delta=1)

    def test_a_bar_chart_counts_the_name_across_when_it_asks_whether_its_bars_are_tall_enough(self) -> None:
        """名前の 1 行を数えずに、帯が名前の 1 行ちょうどの横棒が通ると、PowerPoint の側で名前どうしが重なる。"""
        page = Page("t", DEFAULT, needs_figure=False)
        body = page.body
        just = Rect(body.left, body.top, body.width, 2 * S.gap_s + len(QUARTERS) * LINE)
        chart = {"kind": "bar", "categories": QUARTERS, "series": [NORTH]}
        place_chart(page, None, chart, just, "chart")
        with self.assertRaises(PageFullError) as stopped:
            place_chart(page, None, {**chart, "x": "Sales"}, just, "chart")
        self.assertIn("its name needs", str(stopped.exception))


#: 項目ごとの数が 1 桁から 2 桁に広がる比べ (= 6 項目 × 系列 3 つ。いちばん大きい項目が 30、ほかが 1〜10)
SIX = ["A", "B", "C", "D", "E", "F"]
SPREAD = ({"name": "2023", "values": [30, 8, 5, 3, 2, 1]}, {"name": "2024", "values": [20, 10, 6, 4, 2, 1]},
          {"name": "2025", "values": [12, 9, 7, 4, 3, 2]})
#: 2 桁から 4 桁に広がる比べ (= 最小の目盛りが 10)
WIDE = ({"name": "Count", "values": [4157, 300, 120, 60, 35, 25]},)
LOGGED = {"axis": "log", "ticks": [1, 10, 100]}


def logged(kind: str = "bar", series=SPREAD, **keys) -> Chart:
    """A chart of the six items on a log axis from 1 to 100."""
    return a_chart(kind, series=series, categories=SIX, **{**LOGGED, **keys})


def refusal(kind: str = "bar", series=SPREAD, **keys) -> str:
    """What the page says when it is asked for this chart (= it is a failure if the chart is drawn)."""
    try:
        logged(kind, series, **keys)
    except PageTypeError as refused:
        return str(refused)
    raise AssertionError("the chart was drawn")


class ALogAxis(unittest.TestCase):
    def test_a_bar_chart_and_a_column_chart_say_a_log_axis_the_way_a_strip_does(self) -> None:
        for kind in ("bar", "column"):
            with self.subTest(kind):
                chart = logged(kind)
                self.assertEqual((1, 100, 10), chart.scale)
                self.assertTrue(chart.log)
                self.assertTrue(chart.axis)

    def test_it_is_written_as_a_log_base_ten_axis_from_the_first_tick_to_the_last(self) -> None:
        for kind in ("bar", "column"):
            with self.subTest(kind):
                xml = written(logged(kind))[0]
                value = axis(xml, "valAx")
                self.assertIn('<c:logBase val="10"/>', value)
                self.assertRegex(value, r'<c:min val="1(\.0)?"/>')
                self.assertRegex(value, r'<c:max val="100(\.0)?"/>')
                self.assertRegex(value, r'<c:majorUnit val="10(\.0)?"/>')
                self.assertNotIn("logBase", axis(xml, "catAx"))

    def test_a_chart_that_says_no_axis_is_written_as_it_always_was(self) -> None:
        for kind in ("bar", "column"):
            with self.subTest(kind):
                chart = a_chart(kind, series=SPREAD, categories=SIX)
                self.assertFalse(chart.log)
                self.assertIsNone(chart.scale)
                xml = written(chart)[0]
                self.assertNotIn("logBase", xml)
                self.assertIn('<c:crosses val="autoZero"/>', axis(xml, "catAx"))
                self.assertIn('<c:scaling><c:min val="0.0"/></c:scaling>', axis(xml, "valAx"))
                self.assertNotIn("<c:numFmt", axis(xml, "valAx"))

    def test_a_linear_scale_is_still_written_as_a_linear_axis(self) -> None:
        for kind in ("bar", "column"):
            with self.subTest(kind):
                chart = a_chart(kind, series=SPREAD, categories=SIX, scale={"from": 0, "to": 40, "step": 10})
                self.assertFalse(chart.log)
                xml = written(chart)[0]
                self.assertNotIn("logBase", xml)
                self.assertIn('<c:crosses val="autoZero"/>', axis(xml, "catAx"))
                self.assertNotIn("<c:numFmt", axis(xml, "valAx"))

    def test_its_ticks_are_read_and_refused_the_way_a_strip_reads_them(self) -> None:
        strip = {"kind": "strip", "axis": "log", "categories": SIX,
                 "series": [{"name": "n", "values": [[2]] * len(SIX)}]}
        for ticks in ([1, 3, 10], [1, 100], [10, 1], [0, 1, 10], [1], "1, 10", [1, "10"]):
            with self.subTest(ticks=ticks):
                with self.assertRaises(PageTypeError) as asked:
                    build({"type": "chart", "title": "t", "chart": {**strip, "ticks": ticks}})
                self.assertEqual(str(asked.exception), refusal(ticks=ticks))

    def test_an_axis_that_is_not_log_and_ticks_with_no_axis_are_refused(self) -> None:
        self.assertIn('`axis = "log"`', refusal(axis="linear"))
        self.assertIn("'linear'", refusal(axis="linear"))
        for keys in ({"ticks": [1, 10, 100]}, {"axis": "log"}):
            with self.subTest(keys=keys), self.assertRaises(PageTypeError):
                a_chart("bar", series=SPREAD, categories=SIX, **keys)

    def test_only_bars_and_columns_take_a_log_axis(self) -> None:
        for kind in ("line", "stacked", "waterfall"):
            with self.subTest(kind):
                self.assertIn("bars and columns", refusal(kind))

    def test_it_is_not_written_beside_a_scale_callouts_notes_or_bare(self) -> None:
        for keys, word in (({"scale": {"from": 0, "to": 100, "step": 10}}, "scale"),
                           ({"callouts": [{"at": "A", "series": "2023", "text": "x"}]}, "callouts"),
                           ({"notes": ["a", "", "", "", "", ""]}, "notes"),
                           ({"bare": True}, "bare")):
            with self.subTest(word):
                self.assertIn(word, refusal("bar", **keys))

    def test_a_value_outside_the_ticks_or_at_zero_or_below_is_refused_by_where_it_is(self) -> None:
        for value, where in ((0.5, "B (2024)"), (101, "B (2024)"), (0, "B (2024)"), (-3, "B (2024)")):
            with self.subTest(value=value):
                series = ({**SPREAD[0]}, {"name": "2024", "values": [20, value, 6, 4, 2, 1]}, SPREAD[2])
                said = refusal("column", series)
                self.assertIn(where, said)
                self.assertIn(f"{value:g}", said)
                self.assertIn("1 to 100", said)

    def test_with_one_series_the_refusal_names_the_item_alone(self) -> None:
        said = refusal("bar", ({"name": "Count", "values": [4157, 300, 120, 60, 35, 25]},))
        self.assertIn("A is 4157", said)
        self.assertNotIn("(Count)", said)

    def test_the_two_ends_of_the_ticks_are_inside_the_axis(self) -> None:
        series = ({"name": "n", "values": [1, 100, 10, 10, 10, 10]},)
        self.assertEqual((1, 100, 10), logged("bar", series).scale)

    def test_the_bars_stand_on_the_first_tick_where_the_axis_of_the_items_crosses_by_default(self) -> None:
        """1 以上から始まる対数の軸は、既定の交わり方が最小の目盛り (= 1 の所、または 1 が範囲の外なら最小) になる。"""
        for kind in ("bar", "column"):
            for ticks in ([1, 10, 100], [10, 100, 1000]):
                with self.subTest(kind=kind, ticks=ticks):
                    series = ({"name": "n", "values": [ticks[0]] * len(SIX)},)
                    xml = written(logged(kind, series, ticks=ticks))[0]
                    self.assertIn('<c:crosses val="autoZero"/>', axis(xml, "catAx"))
        self.assertIn('<c:crosses val="max"/>', axis(written(logged("bar"))[0], "valAx"),
                      "the value axis of a bar chart still sits at the foot")

    def test_ticks_that_start_below_one_are_refused_with_the_way_out_in_a_smaller_unit(self) -> None:
        """1 より小さい目盛りの軸は、既定の交わり方だと棒が 1 から下へ垂れ、書くと描く側が数字を軸の側へ置く。"""
        for kind in ("bar", "column"):
            for ticks in ([0.1, 1, 10], [0.01, 0.1, 1, 10]):
                with self.subTest(kind=kind, ticks=ticks):
                    said = refusal(kind, ({"name": "n", "values": [0.5, 1, 10, 5, 5, 5]},), ticks=ticks)
                    self.assertIn(str(ticks), said)
                    self.assertIn("1 or more", said)
                    self.assertIn("smaller unit", said)

    def test_a_strip_still_takes_ticks_below_one(self) -> None:
        build({"type": "chart", "title": "t", "chart": {"kind": "strip", "axis": "log", "ticks": [0.1, 1, 10],
                                                          "categories": ["a"],
                                                          "series": [{"name": "n", "values": [[0.5, 2]]}]}})

    def test_one_is_the_first_tick_a_bar_chart_may_start_at(self) -> None:
        self.assertEqual((1, 10, 10), logged("bar", ({"name": "n", "values": [1, 10, 5, 5, 5, 5]},),
                                             ticks=[1, 10]).scale)

    def test_the_wide_example_starts_at_ten(self) -> None:
        chart = logged("column", WIDE, ticks=[10, 100, 1000, 10000])
        self.assertEqual((10, 10000, 10), chart.scale)

    def test_series_legend_labels_and_names_work_as_on_a_linear_chart(self) -> None:
        extras = {"x": "Count (cases)", "y": "Item", "highlight": "2025"}
        for kind in ("bar", "column"):
            with self.subTest(kind):
                log, linear = logged(kind, **extras), a_chart(kind, series=SPREAD, categories=SIX, **extras)
                for field in ("legend", "colour", "x_title", "y_title"):
                    self.assertEqual(getattr(linear, field), getattr(log, field), field)
                self.assertEqual([s.colour for s in linear.series], [s.colour for s in log.series])
                self.assertEqual([s.number_format for s in linear.series], [s.number_format for s in log.series])
                log_xml, linear_xml = written(log)[0], written(linear)[0]
                self.assertEqual(3, log_xml.count("<c:ser>"))
                self.assertIn("<c:legend>", log_xml)
                self.assertEqual(linear_xml.count("<c:dLbls>"), log_xml.count("<c:dLbls>"))
                self.assertEqual((title_of(linear_xml, "catAx"), title_of(linear_xml, "valAx")),
                                 (title_of(log_xml, "catAx"), title_of(log_xml, "valAx")))

    def test_with_no_numbers_on_the_bars_the_axis_still_carries_them(self) -> None:
        chart = logged("bar", labels=False)
        self.assertEqual("", chart.series[0].number_format)
        self.assertTrue(chart.axis)
        self.assertNotIn("<c:dLbls>", written(chart)[0])

    def test_the_numbers_of_its_ticks_are_thousands_apart(self) -> None:
        xml = written(logged("bar", ticks=[1, 10, 100, 1000],
                             series=({"name": "n", "values": [1, 1000, 10, 10, 10, 10]},)))[0]
        self.assertIn('<c:numFmt formatCode="#,##0" sourceLinked="0"/>', axis(xml, "valAx"))

    def test_the_listing_of_types_says_a_bar_takes_a_log_axis(self) -> None:
        self.assertIn('axis = "log", ticks = [1, 10, 100, …] (= a bar chart on a log axis', types.describe())


if __name__ == "__main__":
    unittest.main()
