"""The figures of a page: a loose picture, ranges that differ, charts and pictures with no name, and reading order."""

from __future__ import annotations

#: its pages hold what each check reads and nothing more (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True

import unittest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from checks.laid_project import Project, cells, page, rows  # noqa: E402

from pptx_agent_maker.checks import DECLARED  # noqa: E402
from pptx_agent_maker.checks.declared import (loose_picture, numbering_way, other_scales, reading_order,
                                              unnamed_pictures, untitled_chart)


def chart(values: str = "[3, 5]", more: str = "") -> str:
    return ('{ chart = { kind = "column", y = "件数", categories = ["前", "後"], '
            f'series = [{{ name = "件数", values = {values} }}]{more} }} }}')


def panel(heading: str, inside: str) -> str:
    return f'{{ panel = {{ heading = "{heading}", rows = [ {{ cells = [ {inside} ] }} ] }} }}'


def card(heading: str) -> str:
    return f'{{ card = {{ heading = "{heading}", body = "短い" }} }}'


def picture(name: str, caption: str = "") -> str:
    said = f', caption = "{caption}"' if caption else ""
    return f'{{ figure = "{name}"{said} }}'


class Figures(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.project = Project()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.project.close()

    def said(self, check, pages: str, config: dict | None = None):
        return self.project.said(check, pages, config)

    def test_they_run_with_the_other_checks_and_each_is_switched_off_by_name(self) -> None:
        checks = (loose_picture, other_scales, untitled_chart, reading_order, numbering_way, unnamed_pictures)
        pages = page(cells(picture("square.png"), picture("square.png"))) + page(cells(chart(), chart("[30, 50]")))
        for check in checks:
            with self.subTest(check=check.NAME):
                self.assertIn(check, DECLARED)
                self.assertEqual([], self.said(check, pages, {check.NAME: False}))

    def test_a_picture_under_6_tenths_of_its_frame_is_told_and_one_near_its_shape_is_not(self) -> None:
        found = self.said(loose_picture, page('figure = "square.png"', kind="figure"))
        self.assertIn("square.png", found[0][1])
        self.assertEqual([], self.said(loose_picture, page('figure = "wide.png"', kind="figure")))
        four = ", ".join(f'{{ figure = "{name}.png" }}' for name in ("circle", "square", "ring", "circle"))
        inside = ('periods = ["1", "2", "3", "4", "5", "6"]\nlanes = [ { name = "案", bars = [ '
                  f'{{ from = 2, to = 4, text = "3 組で確認", rows = [ {{ cells = [ {four} ] }} ] }} ] }} ]')
        self.assertEqual([], self.said(loose_picture, page(inside, kind="timeline")))

    def test_one_axis_name_in_two_ranges_is_told_and_close_numbers_are_not(self) -> None:
        self.assertIn("up to 5 and up to 50", self.said(other_scales, page(cells(chart(), chart("[30, 50]"))))[0][1])
        self.assertEqual([], self.said(other_scales, page(cells(chart(), chart("[4, 6]")))))
        same = ', axis = "linear", scale = { from = 0, to = 60, step = 20 }'
        self.assertEqual([], self.said(other_scales, page(cells(chart(more=same), chart("[30, 50]", same)))))
        other = ', axis = "linear", scale = { from = 0, to = 80, step = 20 }'
        self.assertIn("0 to 60 against 0 to 80",
                      self.said(other_scales, page(cells(chart(more=same), chart("[30, 50]", other))))[0][1])

    def test_bars_that_do_not_start_at_0_are_told(self) -> None:
        cut = ', axis = "linear", scale = { from = 1, to = 5, step = 1 }'
        self.assertIn("starts at 1, not 0", self.said(other_scales, page(cells(chart(more=cut))))[0][1])

    def test_charts_with_no_name_are_told_and_charts_under_a_name_are_not(self) -> None:
        found = self.said(untitled_chart, page(cells(chart(), chart())))
        self.assertIn("2 of 2 charts", found[0][1])
        self.assertEqual([], self.said(untitled_chart, page(cells(panel("前", chart()), panel("後", chart())))))
        stacked = f'{{ panel = {{ heading = "2 回分", rows = [ {{ cells = [ {chart()} ] }}, {{ cells = [ {chart()} ] }} ] }} }}'
        self.assertEqual([], self.said(untitled_chart, page(cells(stacked))))
        named = rows('{ text = "前の回" }, { text = "今の回" }', f"{chart()}, {chart()}")
        self.assertEqual([], self.said(untitled_chart, page(named)))
        self.assertEqual([], self.said(untitled_chart, page(cells(chart()))))

    def test_3_figures_with_no_number_are_told_and_numbered_ones_are_not(self) -> None:
        two = (chart(), picture("square.png", "絵"))

        def three(*headings: str) -> str:
            inside = (chart(), picture("square.png", "絵"), chart(more=', x = "回"'))
            return page(cells(*(panel(heading, each) for heading, each in zip(headings, inside))))
        self.assertIn("3 figures", self.said(reading_order, three("前", "中", "後"))[0][1])
        self.assertEqual([], self.said(reading_order, three("① 前", "② 中", "③ 後")))
        self.assertEqual([], self.said(reading_order, page(cells(*two))))
        compared = cells(picture("square.png", "入力"), picture("square.png", "出力"), picture("square.png", "正解"))
        self.assertEqual([], self.said(reading_order, page(compared)))

    def test_numbers_across_on_one_page_and_down_on_another_are_told(self) -> None:
        across = page(cells(card("① 前"), card("② 後")))
        down = page(rows(card("① 前"), card("② 後")))
        found = self.said(numbering_way, across + across + down)
        self.assertEqual([3], [number for number, _why in found])
        self.assertIn("down here and across on page 1", found[0][1])
        self.assertEqual([], self.said(numbering_way, across + across))
        self.assertEqual([], self.said(numbering_way, across + page(rows(card("前"), card("後")))))

    def test_a_picture_with_no_name_among_pictures_in_a_row_is_told(self) -> None:
        found = self.said(unnamed_pictures, page(cells(picture("square.png", "入力"), picture("circle.png"))))
        self.assertIn("1 of 2 pictures", found[0][1])
        self.assertIn("circle.png", found[0][1])
        both = cells(picture("square.png", "入力"), picture("circle.png", "正解"))
        self.assertEqual([], self.said(unnamed_pictures, page(both)))
        alone = cells(panel("入力", picture("square.png")), panel("正解", picture("circle.png")))
        self.assertEqual([], self.said(unnamed_pictures, page(alone)))
        above = rows('{ text = "入力" }, { text = "正解" }', f'{picture("square.png")}, {picture("circle.png")}')
        self.assertEqual([], self.said(unnamed_pictures, page(above)))


if __name__ == "__main__":
    unittest.main()
