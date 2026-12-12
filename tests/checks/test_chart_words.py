"""The words inside a chart (= its title, axis names, item names and series names) are read by the checks that read a page's words.

⚠ **グラフの部品 (`ppt/charts/`) の中の字は、頁の XML の外に在る。**頁の字だけを読む検査には見えず、箱の中のグラフが
増えるほど、見えない字も増える。内部の名前・差し替え忘れ・小さすぎる字・語の途中の折れを、グラフの中でも言う。
"""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Emu, Pt

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker._common.slide import read  # noqa: E402
from pptx_agent_maker.checks.rules import broken_words, internal_names, type_floor, unreplaced  # noqa: E402

#: 1 cm = 360000 EMU
CM = 360000
#: the chart's frame: 8 cm across, 5 cm high
FRAME = (Emu(CM), Emu(CM), Emu(8 * CM), Emu(5 * CM))
#: 40 capital letters at 12 pt are wider than 8 cm (= 18 pt each), 9 are not
LONG, SHORT = "ABCDEFGHIJKLMNOPQRSTUVWXYZABCDEFGHIJKLMN", "ABCDEFGHI"


class ADeckWithAChart(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def chart(self, *, title: str | None = None, axis: str | None = None, categories=("Alpha", "Beta"),
              series: str = "Sales", size: float | None = 12, title_size: float | None = None,
              frame=FRAME, name: str = "deck.pptx") -> Path:
        """One page holding one column chart whose words are the ones given (= `size` is the whole chart's text)."""
        deck = Presentation()
        deck.slide_width, deck.slide_height = Emu(DEFAULT.slide.width), Emu(DEFAULT.slide.height)
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        data = CategoryChartData()
        data.categories = list(categories)
        data.add_series(series, [1, 2])
        data.add_series("Costs", [2, 1])
        chart = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, *frame, data).chart
        if size is not None:
            chart.font.size = Pt(size)
        chart.has_title = title is not None
        if title is not None:
            chart.chart_title.text_frame.text = title
            if title_size is not None:
                chart.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(title_size)
        chart.value_axis.has_title = axis is not None
        if axis is not None:
            chart.value_axis.axis_title.text_frame.text = axis
        path = Path(self.tmp.name) / name
        deck.save(str(path))
        return path


    def unsized(self, deck: Path) -> Path:
        """The same deck with every size and face the chart part writes taken out (= a chart that leaves them to the application)."""
        out = deck.with_name("unsized.pptx")
        with zipfile.ZipFile(deck) as source, zipfile.ZipFile(out, "w") as target:
            for item in source.infolist():
                data = source.read(item)
                if item.filename.startswith("ppt/charts/chart"):
                    data = re.sub(rb'(<a:(?:rPr|defRPr)\b[^>]*?) sz="\d+"', rb"\1", data)
                target.writestr(item, data)
        return out


class TheNamesOfOurFiles(ADeckWithAChart):
    def test_each_place_a_chart_keeps_words_is_read(self) -> None:
        places = {"title": {"title": "see tests/run.py"}, "axis": {"axis": "from config.toml"},
                  "item": {"categories": ("a/b.json", "Beta")}, "series": {"series": "src/module"}}
        for place, words in places.items():
            with self.subTest(place):
                found = internal_names.run(self.chart(**words), {})
                self.assertEqual([("internal_names", 1)], [(f.check, f.page) for f in found])

    def test_a_chart_with_ordinary_words_is_not_told(self) -> None:
        self.assertEqual([], internal_names.run(self.chart(title="Orders", axis="Count"), {}))

    def test_an_item_name_kept_for_each_series_is_told_once(self) -> None:
        self.assertEqual(1, len(internal_names.run(self.chart(categories=("a/b.json", "Beta")), {})))


class WordsTheSpecimenLeftBehind(ADeckWithAChart):
    CONFIG = {"stale_words": ["W3"]}

    def test_a_stale_word_in_a_chart_is_told_on_the_page_of_the_chart(self) -> None:
        for place, words in {"title": {"title": "W3 orders"}, "axis": {"axis": "W3 (n)"},
                             "item": {"categories": ("W3", "W4")}, "series": {"series": "W3 sales"}}.items():
            with self.subTest(place):
                self.assertEqual([1], [f.page for f in unreplaced.run(self.chart(**words), self.CONFIG)])

    def test_a_chart_without_it_and_a_project_without_the_words_say_nothing(self) -> None:
        self.assertEqual([], unreplaced.run(self.chart(title="Orders"), self.CONFIG))
        self.assertEqual([], unreplaced.run(self.chart(title="W3 orders"), {}))


class TypeTooSmallToRead(ADeckWithAChart):
    def test_the_text_of_a_whole_chart_below_the_floor_is_told_once(self) -> None:
        found = type_floor.run(self.chart(size=7, categories=("A", "B", "C")), {})
        self.assertEqual(["7pt"], [f.what.split()[0] for f in found])
        self.assertIn("in a chart", found[0].what)

    def test_the_run_of_a_title_below_the_floor_is_told_and_the_text_around_it_is_not(self) -> None:
        found = type_floor.run(self.chart(title="Orders", size=12, title_size=8), {})
        self.assertEqual(["8pt"], [f.what.split()[0] for f in found])

    def test_text_at_the_floor_and_a_chart_that_writes_no_size_are_not_told(self) -> None:
        self.assertEqual([], type_floor.run(self.chart(title="Orders", size=10), {}))
        small = self.chart(title="Orders", size=7)
        self.assertTrue(type_floor.run(small, {}))
        self.assertEqual([], type_floor.run(self.unsized(small), {}), "a size the file does not write cannot be measured")

    def test_the_floor_of_a_page_is_the_floor_of_its_charts(self) -> None:
        deck = self.chart(size=12)
        self.assertEqual([], type_floor.run(deck, {}))
        self.assertEqual(1, len(type_floor.run(deck, {"type_floor": 14})))
        self.assertEqual(1, len(type_floor.run(deck, {"type_floor": 8, "type_floor_of": {1: 14}})))
        self.assertEqual([], type_floor.run(deck, {"type_floor_of": {1: 8}}))


class AWordBrokenInTheMiddle(ADeckWithAChart):
    def test_a_word_wider_than_the_whole_chart_is_told_wherever_it_stands(self) -> None:
        for place, words in {"title": {"title": LONG}, "axis": {"axis": LONG},
                             "item": {"categories": (LONG, "Beta")}, "series": {"series": LONG}}.items():
            with self.subTest(place):
                found = broken_words.run(self.chart(**words), {})
                self.assertEqual([(f"'{LONG}'", 1)], [(f.what, f.page) for f in found])
                self.assertIn("whole chart is 8.00 cm across", found[0].why)

    def test_a_word_that_fits_the_chart_and_text_of_no_size_are_not_told(self) -> None:
        self.assertEqual([], broken_words.run(self.chart(title=SHORT, categories=(SHORT, "Beta")), {}))
        self.assertEqual([], broken_words.run(self.unsized(self.chart(title=LONG)), {}))

    def test_a_word_wider_than_the_chart_is_not_told_in_a_chart_wide_enough(self) -> None:
        wide = (Emu(CM), Emu(CM), Emu(24 * CM), Emu(5 * CM))
        self.assertEqual([], broken_words.run(self.chart(title=LONG, frame=wide), {}))

    def test_a_name_longer_than_the_chart_is_across_but_not_high_is_not_told(self) -> None:
        """It may stand sideways (= the name of an axis up the side), so the room is the larger side of the frame."""
        tall = (Emu(CM), Emu(CM), Emu(4 * CM), Emu(24 * CM))
        self.assertEqual([], broken_words.run(self.chart(axis=LONG[:30], frame=tall), {}))
        short = (Emu(CM), Emu(CM), Emu(4 * CM), Emu(8 * CM))
        self.assertEqual(1, len(broken_words.run(self.chart(axis=LONG[:30], frame=short), {})))

    def test_a_word_in_the_item_names_of_two_series_is_told_once(self) -> None:
        self.assertEqual(1, len(broken_words.run(self.chart(categories=(LONG, "Beta")), {})))

    def test_the_page_a_chart_stands_on_is_the_page_told(self) -> None:
        deck = self.chart(title=LONG)
        self.assertEqual([1], [page.number for page in read(deck)])


if __name__ == "__main__":
    unittest.main()
