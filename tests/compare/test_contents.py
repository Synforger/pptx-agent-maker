"""What a deck gained, lost or moved between two builds, as `compare` says it under the pixels.

⚠ **資料は python-pptx で 2 回別々に組む。**頁の id が並び順で振られる (= 組み直した版どうし) 形を、そのまま作るため。
"""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, replace
from pathlib import Path
from unittest import mock

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "preview" / "src"))

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker.compare import PageDifference, compare_contents, render_contents  # noqa: E402

DOT = REPO / "tests" / "data" / "dot.png"


@dataclass(frozen=True)
class Page:
    """One page to build: a title, three lines, and what else it holds."""

    title: str
    lines: tuple[str, ...] = ()
    pictures: int = 0
    #: (= kind, categories, series names)
    chart: tuple[XL_CHART_TYPE, tuple[str, ...], tuple[str, ...]] | None = None
    #: 表の行 (= 1 行目が頭)
    table: tuple[tuple[str, ...], ...] = ()

    def said(self) -> tuple[str, ...]:
        return self.lines or tuple(f"{self.title} line {number}" for number in (1, 2, 3))


def deck(path: Path, pages: list[Page]) -> Path:
    built = Presentation()
    for page in pages:
        slide = built.slides.add_slide(built.slide_layouts[6])
        frame = slide.shapes.add_textbox(Inches(0), Inches(0), Inches(6), Inches(2)).text_frame
        frame.text = page.title
        for line in page.said():
            frame.add_paragraph().text = line
        for number in range(page.pictures):
            slide.shapes.add_picture(str(DOT), Inches(number), Inches(3), Inches(1), Inches(1))
        if page.chart:
            kind, categories, names = page.chart
            data = CategoryChartData()
            data.categories = categories
            for name in names:
                data.add_series(name, [1] * len(categories))
            slide.shapes.add_chart(kind, Inches(0), Inches(3), Inches(6), Inches(3), data)
        if page.table:
            table = slide.shapes.add_table(len(page.table), len(page.table[0]),
                                           Inches(0), Inches(5), Inches(6), Inches(1)).table
            for row, cells in enumerate(page.table):
                for column, words in enumerate(cells):
                    table.cell(row, column).text = words
    built.save(path)
    return path


PAGES = [Page("Sales by region"), Page("How the orders moved"), Page("What we do next"), Page("Who does what")]
CHART = (XL_CHART_TYPE.COLUMN_CLUSTERED, ("Q1", "Q2", "Q3"), ("Revenue", "Cost"))
TABLE = (("Item", "Price", "Margin"), ("Pen", "1", "2"), ("Ink", "3", "4"))


class Comparing(unittest.TestCase):

    def said(self, before: list[Page], after: list[Page]) -> list[str]:
        with tempfile.TemporaryDirectory() as folder:
            return compare_contents(deck(Path(folder) / "before.pptx", before), deck(Path(folder) / "after.pptx", after))


class SayingWhatWentAndCame(Comparing):

    def test_a_deck_built_again_without_a_change_has_nothing_to_say(self) -> None:
        pages = [Page("A", pictures=1, chart=CHART, table=TABLE), *PAGES]
        self.assertEqual(self.said(pages, pages), [])
        self.assertEqual(render_contents([]), "contents: nothing added, removed or moved")

    def test_an_added_page_is_told_alone_and_the_pages_after_it_are_not_changed(self) -> None:
        self.assertEqual(self.said(PAGES, [PAGES[0], Page("A page that came in"), *PAGES[1:]]),
                         ["pages 4 -> 5", "added page 2: A page that came in"])

    def test_a_removed_page_is_told_alone_and_the_pages_after_it_are_not_changed(self) -> None:
        self.assertEqual(self.said(PAGES, [PAGES[0], *PAGES[2:]]),
                         ["pages 4 -> 3", "removed page 2: How the orders moved"])

    def test_a_moved_page_is_told_once_with_where_it_was(self) -> None:
        self.assertEqual(self.said(PAGES, [PAGES[2], PAGES[0], PAGES[1], PAGES[3]]),
                         ["moved page 3 -> page 1: What we do next"])

    def test_pictures_are_counted(self) -> None:
        self.assertEqual(self.said([Page("A", pictures=2)], [Page("A", pictures=1)]), ["page 1: pictures 2 -> 1"])

    def test_a_chart_that_went_is_told_with_the_names_it_had(self) -> None:
        self.assertEqual(self.said([Page("A", chart=CHART)], [Page("A")]),
                         ["page 1: charts 1 -> 0",
                          "page 1: chart series 2 -> 0, removed: Revenue, Cost",
                          "page 1: chart categories 3 -> 0, removed: Q1, Q2, Q3"])

    def test_a_series_that_went_is_named(self) -> None:
        after = (CHART[0], CHART[1], ("Revenue",))
        self.assertEqual(self.said([Page("A", chart=CHART)], [Page("A", chart=after)]),
                         ["page 1: chart series 2 -> 1, removed: Cost"])

    def test_a_category_that_went_is_named(self) -> None:
        after = (CHART[0], ("Q1", "Q3"), CHART[2])
        self.assertEqual(self.said([Page("A", chart=CHART)], [Page("A", chart=after)]),
                         ["page 1: chart categories 3 -> 2, removed: Q2"])

    def test_bars_turned_on_their_side_and_another_kind_are_told(self) -> None:
        for kind, told in ((XL_CHART_TYPE.BAR_CLUSTERED, "column -> bar"),
                           (XL_CHART_TYPE.LINE, "column -> line"),
                           (XL_CHART_TYPE.COLUMN_STACKED, "column -> stacked column")):
            with self.subTest(told=told):
                self.assertEqual(self.said([Page("A", chart=CHART)], [Page("A", chart=(kind, *CHART[1:]))]),
                                 [f"page 1: chart kind {told}"])

    def test_a_table_that_went_is_told(self) -> None:
        self.assertEqual(self.said([Page("A", table=TABLE)], [Page("A")]),
                         ["page 1: tables 1 -> 0", "page 1: table rows 3 -> 0",
                          "page 1: table columns 3 -> 0, removed: Item, Price, Margin",
                          "page 1: text 44 -> 19 characters"])

    def test_a_row_that_went_is_counted(self) -> None:
        self.assertEqual(self.said([Page("A", table=TABLE)], [Page("A", table=TABLE[:2])]),
                         ["page 1: table rows 3 -> 2"])

    def test_a_column_that_went_is_named_by_its_head(self) -> None:
        after = tuple(row[:2] for row in TABLE)
        self.assertEqual(self.said([Page("A", table=TABLE)], [Page("A", table=after)]),
                         ["page 1: table columns 3 -> 2, removed: Margin"])

    def test_words_are_told_only_when_the_page_lost_three_in_ten_of_them(self) -> None:
        long = Page("A", lines=("x" * 33, "y" * 33, "z" * 33))
        for last, told in ((3, ["page 1: text 100 -> 70 characters"]), (4, [])):
            with self.subTest(last=last):
                after = replace(long, lines=("x" * 33, "y" * 33, "z" * last))
                self.assertEqual(self.said([long], [after]), told)


class SayingItInTheCommand(unittest.TestCase):
    """`compare` with the drawing left out: where the lines on the contents stand in what is printed."""

    def test_the_lines_stand_under_the_pixels_and_over_the_pages_asked_for_and_leave_the_exit_code(self) -> None:
        found = [PageDifference(number, (100, 50), (100, 50), 0) for number in (1, 2, 3)]
        with tempfile.TemporaryDirectory() as folder:
            before = deck(Path(folder) / "before.pptx", PAGES)
            after = deck(Path(folder) / "after.pptx", [PAGES[0], *PAGES[2:]])
            for asked, code in (((), 0), (("--asked", "2"), 1)):
                out = io.StringIO()
                with (self.subTest(asked=asked), redirect_stdout(out), redirect_stderr(io.StringIO()),
                      mock.patch("pptx_agent_maker.compare.compare_decks", return_value=found)):
                    self.assertEqual(main(["compare", str(before), str(after), *asked]), code)
                    lines = out.getvalue().splitlines()
                    self.assertEqual(lines[3:6], ["changed 0 of 3 pages", "contents: pages 4 -> 3",
                                                  "contents: removed page 2: How the orders moved"])
                    self.assertEqual(lines[6:7], ["asked for and changed: none"] if asked else [])


if __name__ == "__main__":
    unittest.main()
