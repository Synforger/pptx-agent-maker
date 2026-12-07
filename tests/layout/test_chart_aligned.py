"""A column or line chart may stand its categories over the value columns of the table right above or below it.

`align_to = "<表のマスの id>"`。揃えの相手の表は値の列 (= 見出しの列を除く列) を同じ幅に割り、グラフは数字・項目の
名前・値の軸を出さず、描く範囲を値の列の左端から右端に取る。書き出した pptx で、棒の中心と列の中心のずれが列の
幅の 5% 以内 (= 描く範囲の割合から計算) で、`crossBetween = between` が在ることを見る。置けない書き方は止まる。
"""

from __future__ import annotations

#: written when a page of words in boxes alone could be built (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True


import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import build  # noqa: E402

from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker._common.slide import read  # noqa: E402
from pptx_agent_maker.checks._internal.table_cells import table_cells  # noqa: E402
from pptx_agent_maker.layout.parts.elements import Chart, Table  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402

#: 値の列の字の長さが違う表 (= 字の量で割ると列の幅が揃わない)
TABLE = [["Region", "Q1", "Q2", "Q3, the quarter of the launch", "Q4"], ["North", "12", "15", "18", "21"],
         ["South", "11", "14", "20", "13"]]
COLUMN = {"kind": "column", "categories": ["Q1", "Q2", "Q3", "Q4"], "series": [{"name": "Total", "values": [23, 29, 38, 34]}]}
#: 棒の中心と列の中心のずれの上限 (= 列の幅に対する割合。約束の合格)
SHIFT_SHARE = 0.05
MANUAL = re.compile(r'<c:manualLayout>.*?<c:x val="([\d.]+)"/>.*?<c:w val="([\d.]+)"/>', re.S)


def page(chart=COLUMN, *, below=False, table=TABLE, table_cell=None, chart_cell=None, between=None):
    """A compose page: a chart aligned to a table, the chart above it (or below it with `below`)."""
    charted = {"chart": chart, "align_to": "orders"} | (chart_cell or {})
    tabled = {"table": table, "id": "orders"} | (table_cell or {})
    rows = [{"cells": [charted]}, {"cells": [tabled]}]
    if below:
        rows.reverse()
    if between:
        rows.insert(1, {"cells": [between]})
    return build({"type": "compose", "title": "Orders by quarter", "rows": rows})


def centres(built) -> tuple[list[float], list[float], list[int]]:
    """The middles of the categories (= from the plot the chart holds) and of the table's value columns, and their widths."""
    elements = built.build()
    chart = next(element for element in elements if isinstance(element, Chart))
    table = next(element for element in elements if isinstance(element, Table))
    x, _y, w, _h = chart.pinned.inner
    left, width = chart.rect.left + x * chart.rect.width, w * chart.rect.width
    count = len(chart.categories)
    bars = [left + width * (index + 0.5) / count for index in range(count)]
    columns = [table.rect.left + sum(table.widths[:index]) + table.widths[index] / 2
               for index in range(1, len(table.widths))]
    return bars, columns, list(table.widths[1:])


class TheBarsStandOverTheColumns(unittest.TestCase):

    def test_above_and_below_the_table_each_bar_stands_at_the_middle_of_its_column(self) -> None:
        for below in (False, True):
            with self.subTest(below=below):
                bars, columns, widths = centres(page(below=below))
                for bar, column, width in zip(bars, columns, widths):
                    self.assertLessEqual(abs(bar - column), width * SHIFT_SHARE)

    def test_a_line_stands_its_points_over_the_columns_too(self) -> None:
        bars, columns, widths = centres(page({**COLUMN, "kind": "line"}))
        for bar, column, width in zip(bars, columns, widths):
            self.assertLessEqual(abs(bar - column), width * SHIFT_SHARE)

    def test_the_value_columns_of_the_table_share_alike_and_the_heading_column_keeps_its_width(self) -> None:
        table = next(element for element in page().build() if isinstance(element, Table))
        alone = DEFAULT.column_widths(TABLE, table.rect.width)
        self.assertEqual(table.widths[0], alone[0])
        self.assertLessEqual(max(table.widths[1:]) - min(table.widths[1:]), len(table.widths))
        self.assertEqual(sum(table.widths), table.rect.width)

    def test_a_table_no_chart_aligns_to_keeps_the_widths_of_its_words(self) -> None:
        built = build({"type": "compose", "title": "x", "rows": [
            {"cells": [{"chart": COLUMN}]}, {"cells": [{"table": TABLE, "id": "orders"}]}]})
        table = next(element for element in built.build() if isinstance(element, Table))
        self.assertEqual(list(table.widths), DEFAULT.column_widths(TABLE, table.rect.width))

    def test_written_ratio_whose_value_columns_share_alike_is_kept(self) -> None:
        table = next(element for element in page(table_cell={"table_columns": [2, 1, 1, 1, 1]}).build()
                     if isinstance(element, Table))
        self.assertEqual(table.widths[0], 2 * table.widths[1])

    def test_the_chart_draws_no_numbers_no_names_and_no_value_axis(self) -> None:
        chart = next(element for element in page().build() if isinstance(element, Chart))
        self.assertTrue(chart.aligned)
        self.assertFalse(chart.axis)
        self.assertFalse(chart.legend)
        self.assertEqual({series.number_format for series in chart.series}, {""})
        self.assertEqual(chart.y_title, "")


class ThePlotLeavesNoRoomForNames(unittest.TestCase):

    def plot(self, chart) -> tuple[float, float, Chart]:
        drawn = next(element for element in page(chart).build() if isinstance(element, Chart))
        _x, y, _w, h = drawn.pinned.inner
        return drawn.rect.top + y * drawn.rect.height, drawn.rect.top + (y + h) * drawn.rect.height, drawn

    def test_the_plot_stands_a_small_gap_inside_its_cell_above_and_below(self) -> None:
        top, bottom, chart = self.plot(COLUMN)
        gap = DEFAULT.spacing.gap_s
        self.assertAlmostEqual(top, chart.rect.top + gap, delta=1)
        self.assertAlmostEqual(bottom, chart.rect.bottom - gap, delta=1)

    def test_a_name_of_the_across_axis_takes_its_line_under_the_plot(self) -> None:
        _top, bottom, chart = self.plot({**COLUMN, "x": "Quarter"})
        gap, line = DEFAULT.spacing.gap_s, DEFAULT.line_height()
        self.assertAlmostEqual(bottom, chart.rect.bottom - gap - line - gap, delta=1)


class TheDeckHoldsThePlot(unittest.TestCase):

    def test_in_the_deck_each_bar_stands_within_a_twentieth_of_its_column_and_the_axis_crosses_between(self) -> None:
        folder = Path(tempfile.mkdtemp())
        deck = new_deck()
        add_page(deck, page().build())
        path = save(deck, folder / "deck.pptx")
        with zipfile.ZipFile(path) as archive:
            chart_xml = next(archive.read(name).decode() for name in archive.namelist()
                             if re.fullmatch(r"ppt/charts/chart\d+\.xml", name))
        self.assertIn('<c:crossBetween val="between"/>', chart_xml)
        self.assertIn('<c:tickLblPos val="none"/>', chart_xml)
        x, w = (float(value) for value in MANUAL.search(chart_xml).groups())
        (slide,) = read(path)
        frame = next(shape for shape in slide.shapes() if shape.kind == "graphicFrame" and "c:chart" in shape.xml)
        table = next(shape for shape in slide.shapes() if table_cells(shape))
        heading = [cell for cell in table_cells(table) if cell.row == 0]
        left, width = frame.left + x * frame.width, w * frame.width
        for index, cell in enumerate(heading[1:]):
            bar = left + width * (index + 0.5) / (len(heading) - 1)
            with self.subTest(column=cell.words):
                self.assertLessEqual(abs(bar - (cell.left + cell.width / 2)), cell.width * SHIFT_SHARE)


class TheNumbersStandUnderTheBars(unittest.TestCase):

    def cells(self, built) -> list:
        folder = Path(tempfile.mkdtemp())
        deck = new_deck()
        add_page(deck, built.build())
        (slide,) = read(save(deck, folder / "deck.pptx"))
        return next(table_cells(shape) for shape in slide.shapes() if table_cells(shape))

    def test_the_value_columns_of_the_table_a_chart_aligns_to_are_centred(self) -> None:
        for cell in self.cells(page()):
            with self.subTest(row=cell.row, column=cell.column):
                self.assertEqual('algn="ctr"' in cell.xml, cell.column > 0)

    def test_a_table_no_chart_aligns_to_keeps_its_words_to_the_left(self) -> None:
        built = build({"type": "compose", "title": "x", "rows": [
            {"cells": [{"chart": COLUMN}]}, {"cells": [{"table": TABLE, "id": "orders"}]}]})
        self.assertFalse(any('algn="ctr"' in cell.xml for cell in self.cells(built)))


class WhereAChartCannotAlign(unittest.TestCase):

    def stops(self, *said, **written) -> None:
        with self.assertRaises(PageTypeError) as stopped:
            page(**written).build()
        for words in said:
            self.assertIn(words, str(stopped.exception))

    def test_a_category_count_that_is_not_the_value_columns(self) -> None:
        self.stops("3 categories", "4 value columns",
                   chart={**COLUMN, "categories": ["Q1", "Q2", "Q3"], "series": [{"name": "T", "values": [1, 2, 3]}]})

    def test_a_row_between_the_chart_and_the_table(self) -> None:
        self.stops("row right above or below", between={"text": "Between them"})

    def test_a_cell_on_a_grid(self) -> None:
        with self.assertRaises(PageTypeError) as stopped:
            build({"type": "compose", "title": "x", "grid": {"columns": [1], "rows": [1, 1]}, "cells": [
                {"at": [1, 1], "chart": COLUMN, "align_to": "orders"},
                {"at": [2, 1], "table": TABLE, "id": "orders"}]})
        self.assertIn("grid", str(stopped.exception))
        self.assertIn("`rows`", str(stopped.exception))

    def test_an_id_no_cell_has_and_a_cell_that_holds_no_table(self) -> None:
        self.stops("no cell of the page has that `id`", table_cell={"id": "other"})
        with self.assertRaises(PageTypeError) as stopped:
            build({"type": "compose", "title": "x", "rows": [
                {"cells": [{"chart": COLUMN, "align_to": "words"}]},
                {"cells": [{"text": "Some words", "id": "words"}]}]})
        self.assertIn("holds a text", str(stopped.exception))

    def test_a_chart_whose_categories_do_not_run_across(self) -> None:
        self.stops("`align_to` takes a column or a line chart", chart={**COLUMN, "kind": "bar"})

    def test_what_the_table_says_instead(self) -> None:
        for key, value in (("y", "Orders"), ("scale", [0, 40]), ("axis", "log"), ("ticks", [1, 10]),
                           ("callouts", [{"at": "Q1", "text": "low"}]), ("notes", ["a", "b", "c", "d"]),
                           ("y2", "Share")):
            with self.subTest(key=key):
                self.stops(f"`{key}`", chart={**COLUMN, key: value})

    def test_numbers_on_the_bars(self) -> None:
        self.stops("`labels`", chart={**COLUMN, "labels": True})

    def test_a_legend(self) -> None:
        two = {**COLUMN, "series": [{"name": "A", "values": [1, 2, 3, 4]}, {"name": "B", "values": [2, 3, 4, 5]}]}
        self.stops("`legend = false`", chart=two)
        page({**two, "legend": False}).build()

    def test_a_ratio_whose_value_columns_differ(self) -> None:
        self.stops("share alike", table_cell={"table_columns": [2, 1, 2, 1, 1]})

    def test_a_chart_cell_narrower_than_the_value_columns(self) -> None:
        with self.assertRaises(PageTypeError) as stopped:
            build({"type": "compose", "title": "x", "rows": [
                {"cells": [{"chart": COLUMN, "align_to": "orders"}, {"text": "Beside", "weight": 1}]},
                {"cells": [{"table": TABLE, "id": "orders"}]}]})
        self.assertIn("as wide as the table's", str(stopped.exception))


if __name__ == "__main__":
    unittest.main()
