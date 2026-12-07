"""A pie, a donut, an area and stacked areas: what is refused, each slice's colour, and the kind written out.

見張るのは 4 つ ― 円とドーナツが割合として読めない数を止めること (= 系列 1 つ、切れ目 6 つまで、負の値と合計 0)、
切れ目の色の決まり (= 1 つだけ差し色、残りは灰の濃淡)、書き出した XML の種類と系列の数、数字の置き場 (`c:dLblPos`) を
円にだけ書くこと (= ドーナツと面に書くと PowerPoint が修復を言い、LibreOffice の絵ではこの壊れが見えない)。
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
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402
from support.pages import build  # noqa: E402

P = DEFAULT.palette
SLICES = ["Direct", "Search", "Referral", "Social"]
VISITS = {"name": "Visits", "values": [42, 27, 15, 16]}
MONTHS = ["Jan", "Feb", "Mar"]
STOCK = {"name": "Stock", "values": [32, 40, 38]}


def a_chart(kind: str, **keys) -> Chart:
    if kind in ("pie", "donut"):
        written = {"kind": kind, "categories": SLICES, "series": [VISITS], **keys}
    else:
        written = {"kind": kind, "x": "Month", "y": "Stock (t)", "categories": MONTHS, "series": [STOCK], **keys}
    page = build({"type": "chart", "title": "A chart", "chart": written})
    return next(e for e in page.build() if isinstance(e, Chart))


def refused(kind: str, **keys) -> str:
    try:
        a_chart(kind, **keys)
    except PageTypeError as stopped:
        return str(stopped)
    raise AssertionError("the chart was not refused")


def written(chart: Chart):
    """(the chart as python-pptx reads it back, its XML) once written out."""
    with tempfile.TemporaryDirectory() as tmp:
        deck = new_deck()
        add_page(deck, [chart])
        saved = save(deck, Path(tmp) / "chart.pptx")
        read = next(shape for shape in Presentation(str(saved)).slides[0].shapes if shape.has_chart).chart
        with zipfile.ZipFile(saved) as archive:
            xml = archive.read("ppt/charts/chart1.xml").decode("utf-8")
    return read, xml


class TheColoursOfTheSlices(unittest.TestCase):
    def colours(self, **keys) -> list[str]:
        (series,) = a_chart("pie", **keys).series
        return [colour for _index, colour in series.points]

    def test_the_one_named_stands_out_and_the_rest_go_from_muted_to_rule(self) -> None:
        self.assertEqual([P.muted, P.accent, "A2A2A2", P.rule], self.colours(highlight="Search"))

    def test_unnamed_the_first_slice_leads(self) -> None:
        self.assertEqual([P.accent, P.muted, "A2A2A2", P.rule], self.colours())

    def test_neighbours_differ(self) -> None:
        many = a_chart("donut", categories=list("ABCDEF"), series=[{"name": "s", "values": [1] * 6}])
        colours = [colour for _index, colour in many.series[0].points]
        self.assertEqual(6, len(set(colours)))

    def test_no_legend_and_the_share_printed(self) -> None:
        chart = a_chart("pie")
        self.assertFalse(chart.legend)
        self.assertEqual("0%", chart.series[0].number_format)


class WhatIsRefused(unittest.TestCase):
    def test_more_than_six_slices(self) -> None:
        said = refused("pie", categories=list("ABCDEFG"), series=[{"name": "s", "values": [1] * 7}])
        self.assertIn("6 is the most that read", said)
        self.assertIn("その他", said)

    def test_two_series(self) -> None:
        self.assertIn("from one series", refused("donut", series=[VISITS, {**VISITS, "name": "Again"}]))

    def test_a_negative_slice_and_a_whole_of_nothing(self) -> None:
        self.assertIn("Search is below 0", refused("pie", series=[{"name": "s", "values": [4, -1, 2, 1]}]))
        self.assertIn("add up to 0", refused("pie", series=[{"name": "s", "values": [0, 0, 0, 0]}]))

    def test_a_slice_of_nothing_is_drawn(self) -> None:
        self.assertEqual(4, len(a_chart("pie", series=[{"name": "s", "values": [4, 0, 2, 1]}]).series[0].points))

    def test_the_keys_of_an_axis(self) -> None:
        for key, value in (("x", "a"), ("y", "b"), ("unit", "%"), ("labels", False), ("legend", True),
                           ("callouts", [{"at": "Search", "text": "x"}])):
            with self.subTest(key):
                self.assertIn(f"does not take {key}", refused("pie", **{key: value}))

    def test_a_tone_and_a_highlight_that_is_no_slice(self) -> None:
        self.assertIn("take the `tone` off", refused("pie", series=[{**VISITS, "tone": "good"}]))
        self.assertIn("names one slice", refused("pie", highlight="Visits"))

    def test_stacked_is_a_kind_and_not_a_key(self) -> None:
        self.assertIn("does not take stacked", refused("area", stacked=True))

    def test_an_area_takes_no_callouts(self) -> None:
        self.assertIn("an area has neither", refused("area", callouts=[{"at": "Feb", "text": "x"}]))


class AsWrittenOut(unittest.TestCase):
    def test_each_kind_is_the_chart_it_says_with_its_series(self) -> None:
        two = [STOCK, {**STOCK, "name": "More"}]
        for kind, keys, plot, grouping, count in (
                ("pie", {}, "PiePlot", None, 1),
                ("donut", {}, "DoughnutPlot", None, 1),
                ("area", {}, "AreaPlot", "standard", 1),
                ("stacked_area", {"series": two}, "AreaPlot", "stacked", 2)):
            with self.subTest(kind):
                read, xml = written(a_chart(kind, **keys))
                self.assertEqual([plot], [type(drawn).__name__ for drawn in read.plots])
                self.assertEqual(count, len(read.plots[0].series))
                if grouping:
                    self.assertIn(f'<c:grouping val="{grouping}"/>', xml)

    def test_only_a_pie_says_where_its_numbers_go(self) -> None:
        """⚠ ドーナツと面に `c:dLblPos` を書くと、PowerPoint が修復を言う。"""
        self.assertIn('<c:dLblPos val="bestFit"/>', written(a_chart("pie"))[1])
        for kind in ("donut", "area", "stacked_area"):
            with self.subTest(kind):
                self.assertNotIn("dLblPos", written(a_chart(kind))[1])

    def test_a_slice_carries_its_name_and_its_share_on_two_lines(self) -> None:
        for kind in ("pie", "donut"):
            with self.subTest(kind):
                xml = written(a_chart(kind))[1]
                self.assertIn('<c:showCatName val="1"/>', xml)
                self.assertIn('<c:showPercent val="1"/>', xml)
                self.assertNotIn('<c:showVal val="1"/>', xml)
                self.assertIn("<c:separator>\n</c:separator>", xml)
                self.assertNotIn("<c:legend>", xml)

    def test_a_pie_has_no_axis(self) -> None:
        xml = written(a_chart("pie"))[1]
        self.assertNotIn("<c:valAx>", xml)
        self.assertNotIn("<c:catAx>", xml)

    def test_the_words_on_a_slice_read_on_its_colour(self) -> None:
        """円の大きな切れ目は中に地の上で読める色で、細い切れ目は外に本文の色で。ドーナツは輪の上に地の上で読める色で。"""
        xml = written(a_chart("pie", highlight="Search", series=[{"name": "s", "values": [42, 27, 25, 6]}]))[1]
        labels = re.findall(r"<c:dLbl>.*?</c:dLbl>", xml, re.S)
        self.assertEqual(4, len(labels))
        self.assertEqual(['ctr', 'ctr', 'ctr', 'outEnd'], [re.search(r'<c:dLblPos val="(\w+)"/>', one).group(1)
                                                          for one in labels])
        self.assertIn(f'<a:srgbClr val="{P.paper}"/>', labels[1], "white words on the accent")
        self.assertIn(f'<a:srgbClr val="{P.paper}"/>', labels[0], "white words on the darkest grey")
        self.assertIn(f'<a:srgbClr val="{DEFAULT.palette.ink}"/>', labels[3], "words outside in the ink")
        donut = re.findall(r"<c:dLbl>.*?</c:dLbl>", written(a_chart("donut"))[1], re.S)
        self.assertEqual(4, len(donut))
        self.assertIn(f'<a:srgbClr val="{P.paper}"/>', donut[0])

    def test_each_slice_is_painted(self) -> None:
        xml = written(a_chart("pie", highlight="Search"))[1]
        points = re.findall(r"<c:dPt>.*?</c:dPt>", xml, re.S)
        self.assertEqual(4, len(points))
        self.assertIn(f'<a:srgbClr val="{P.accent}"/>', points[1])

    def test_the_numbers_of_an_area_lie_on_the_paper_between_the_ends(self) -> None:
        xml = written(a_chart("area"))[1]
        labels = re.search(r"<c:dLbls>.*?</c:dLbls>", xml, re.S).group(0)
        self.assertIn(f'<c:spPr><a:solidFill><a:srgbClr val="{P.paper}"/>', labels)
        self.assertIn('<c:crossBetween val="between"/>', xml)
        self.assertIn('<c:crossBetween val="midCat"/>', written(a_chart("area", labels=False))[1])


if __name__ == "__main__":
    unittest.main()
