"""What has to agree over a deck: the agenda and its pages, shades and numbers, and the order of compared names."""

from __future__ import annotations

FIGURE_RULE_LIFTED = True

import unittest
from types import SimpleNamespace

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from checks.laid_project import Project, cells, page  # noqa: E402

from pptx_agent_maker.checks import DECLARED  # noqa: E402
from pptx_agent_maker.checks.declared import agenda_match, compared_order, shade_order  # noqa: E402

BUCKETS = [["導入", ["背景", "目的"]], ["手法", ["構成", "学習"]], ["結果", []]]


def deck(*pages: dict) -> SimpleNamespace:
    return SimpleNamespace(entries=[SimpleNamespace(kind="declare", data={"title": "A page", **data})
                                    for data in pages])


def agenda(highlight=None, buckets=BUCKETS) -> dict:
    return {"type": "agenda", "buckets": buckets, **({} if highlight is None else {"highlight": highlight})}


def kicked(kicker: str) -> dict:
    return {"type": "figure", "kicker": kicker}


def said(check, manifest, config=None) -> list[tuple[int, str]]:
    return [(found.page, found.why) for found in check.run(manifest, None, config or {})]


class Agenda(unittest.TestCase):
    def test_a_chapter_no_agenda_highlights_is_told_in_a_deck_that_walks_its_chapters(self) -> None:
        found = said(agenda_match, deck(agenda(1), agenda(3)))
        self.assertIn("no agenda highlights chapter 2", found[0][1])
        self.assertEqual([], said(agenda_match, deck(agenda(1), agenda(2), agenda(3))))
        self.assertEqual([], said(agenda_match, deck(agenda(2))))
        self.assertEqual([], said(agenda_match, deck(agenda())))

    def test_a_chapter_with_pages_and_no_agenda_is_told(self) -> None:
        found = said(agenda_match, deck(agenda(1), kicked("2-1 構成"), kicked("2-2 学習"), kicked("3-1 結果")))
        self.assertIn("no agenda highlights chapter 2, 3", found[0][1])

    def test_agendas_against_the_order_of_the_chapters_are_told(self) -> None:
        found = said(agenda_match, deck(agenda(2), agenda(1), agenda(3)))
        self.assertEqual([2], [number for number, _why in found])
        self.assertEqual([], said(agenda_match, deck(agenda(1), agenda(2), agenda(3), agenda([1, 2, 3]))))

    def test_a_kicker_no_agenda_lists_and_an_item_no_page_has_are_told(self) -> None:
        walked = [agenda([1, 2, 3]), kicked("1-1 背景"), kicked("1-2 目的"), kicked("2-1 構成")]
        found = said(agenda_match, deck(*walked, kicked("2-3 評価")))
        self.assertIn("2-3", dict(found)[5])
        self.assertIn("no page has the kicker 2-2", dict(found)[1])
        self.assertEqual([], said(agenda_match, deck(*walked, kicked("2-2 学習"))))

    def test_the_numbers_an_agenda_writes_are_the_numbers_read(self) -> None:
        buckets = [["導入", ["1-1 背景", "1-2 目的"]]]
        found = said(agenda_match, deck(agenda(1, buckets), kicked("1-1 背景"), kicked("1-3 範囲")))
        self.assertIn("1-3", dict(found)[3])
        self.assertIn("1-2", dict(found)[1])

    def test_the_numbers_that_count_pages_are_not_sections(self) -> None:
        walked = [agenda([1, 2, 3]), *(kicked(f"1-{number} | 導入") for number in range(1, 6))]
        self.assertEqual([], said(agenda_match, deck(*walked)))

    def test_it_runs_with_the_others_and_is_switched_off(self) -> None:
        self.assertIn(agenda_match, DECLARED)
        self.assertEqual([], said(agenda_match, deck(agenda(2), agenda(1)), {"agenda_match": False}))


def table(*body: tuple[str, int]) -> dict:
    return {"type": "board", "table": [["名", "率"], *([str(number), {"text": words, "shade": level}]
                                                     for number, (words, level) in enumerate(body))]}


class Shades(unittest.TestCase):
    def test_a_ground_against_its_number_is_told_and_one_direction_is_not(self) -> None:
        self.assertIn("column 2", said(shade_order, deck(table(("10", 1), ("20", 3), ("30", 2))))[0][1])
        self.assertEqual([], said(shade_order, deck(table(("10", 1), ("20", 2), ("30", 2)))))
        self.assertEqual([], said(shade_order, deck(table(("10", 3), ("20", 2), ("30", 0)))))

    def test_one_number_on_two_depths_is_told(self) -> None:
        self.assertIn("10 stands on 1 and on 3", said(shade_order, deck(table(("10", 1), ("10", 3))))[0][1])

    def test_one_unit_is_compared_over_the_whole_table_and_two_units_are_not(self) -> None:
        def two(first: str, second: str) -> dict:
            row = lambda name, a, b, x, y: [name, {"text": a, "shade": x}, {"text": b, "shade": y}]
            return {"type": "board", "table": [["名", "a", "b"], row("x", f"10{first}", f"80{second}", 1, 1),
                                               row("y", f"20{first}", f"90{second}", 4, 2)]}
        self.assertTrue(said(shade_order, deck(two("%", "%"))))
        self.assertEqual([], said(shade_order, deck(two("%", "ms"))))

    def test_it_reads_a_table_in_a_cell_and_is_switched_off(self) -> None:
        held = {"type": "compose", "rows": [{"cells": [{"table": table(("10", 1), ("10", 3))["table"]}]}]}
        self.assertIn(shade_order, DECLARED)
        self.assertTrue(said(shade_order, deck(held)))
        self.assertEqual([], said(shade_order, deck(held), {"shade_order": False}))


def bars(*names: str) -> str:
    listed = ", ".join(f'"{name}"' for name in names)
    values = ", ".join(str(number + 1) for number in range(len(names)))
    return page(cells('{ chart = { kind = "column", y = "件", categories = [' + listed + '], '
                      f'series = [{{ name = "件", values = [{values}] }}] }} }}'))


def headed(*names: str) -> str:
    listed = ", ".join(f'"{name}"' for name in ("項目", *names))
    return page(cells(f'{{ table = [[{listed}], ["a", "1", "2", "3"]] }}'))


class Compared(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.project = Project()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.project.close()

    def test_the_same_3_names_in_another_order_are_told_on_the_later_page(self) -> None:
        found = self.project.said(compared_order, bars("甲", "乙", "丙") + headed("甲", "丙", "乙"))
        self.assertEqual([2], [number for number, _why in found])
        self.assertIn("page 1 shows these as 甲, 乙, 丙", found[0][1])

    def test_one_order_another_set_of_names_and_2_names_are_not_told(self) -> None:
        self.assertEqual([], self.project.said(compared_order, bars("甲", "乙", "丙") + headed("甲", "乙", "丙")))
        self.assertEqual([], self.project.said(compared_order, bars("甲", "乙", "丙") + headed("丁", "丙", "乙")))
        self.assertEqual([], self.project.said(compared_order, bars("甲", "乙") + bars("乙", "甲")))

    def test_it_runs_with_the_others_and_is_switched_off(self) -> None:
        self.assertIn(compared_order, DECLARED)
        pages = bars("甲", "乙", "丙") + bars("丙", "乙", "甲")
        self.assertEqual([], self.project.said(compared_order, pages, {"compared_order": False}))


if __name__ == "__main__":
    unittest.main()
