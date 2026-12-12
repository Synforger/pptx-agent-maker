"""A declared chart of categories whose value axis has no name is said, wherever on the page it stands.

値の軸の名前は、縦のグラフは `y`、横棒は `x`。項目の軸の名前は知らせない (= 項目そのものが何かを言う)。点の
グラフは名前が無ければ型が止め、点の列と `bare` の棒は値の軸を持たない。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from pptx_agent_maker.checks import DECLARED  # noqa: E402
from pptx_agent_maker.checks.declared import unnamed_axis  # noqa: E402

COUNTS = {"categories": ["A", "B"], "series": [{"name": "n", "values": [1, 2]}]}


def page(chart: dict | None = None, *, kind: str = "declare", **keys) -> SimpleNamespace:
    data = {"type": "chart", "title": "A chart", **({"chart": {**COUNTS, **chart}} if chart is not None else {}), **keys}
    return SimpleNamespace(kind=kind, data=data)


def said(*pages, config=None) -> list[tuple[int, str]]:
    found = unnamed_axis.run(SimpleNamespace(entries=list(pages)), None, config or {})
    return [(finding.page, finding.check) for finding in found]


class BothAxes(unittest.TestCase):
    def test_a_chart_with_no_axis_names_is_said_once(self) -> None:
        for kind in ("column", "line", "area", "stacked_area", "stacked", "bar", "waterfall", "histogram"):
            with self.subTest(kind):
                self.assertEqual([(1, "unnamed_axis")], said(page({"kind": kind})))

    def test_the_value_axis_is_up_on_a_column_and_across_on_a_bar(self) -> None:
        self.assertEqual([], said(page({"kind": "column", "y": "Count (n)", "x": "Group"})))
        self.assertEqual([], said(page({"kind": "bar", "x": "Count (n)", "y": "Group"})))
        found = unnamed_axis.run(SimpleNamespace(entries=[page({"kind": "bar", "y": "Group"})]), None, {})
        self.assertIn("the value axis in `x`", found[0].why)
        self.assertNotIn("category", found[0].why)

    def test_a_category_axis_with_no_name_is_said_too(self) -> None:
        """A category axis lists names, and the names alone do not say what they are (= class, month)."""
        for chart, key in (({"kind": "column", "y": "Count (n)"}, "`x`"), ({"kind": "bar", "x": "Count (n)"}, "`y`"),
                           ({"kind": "waterfall", "y": "Profit (k$)"}, "`x`")):
            with self.subTest(chart):
                found = unnamed_axis.run(SimpleNamespace(entries=[page(chart)]), None, {})
                self.assertEqual(1, len(found))
                self.assertIn(f"the category axis in {key}", found[0].why)
                self.assertNotIn("value axis", found[0].why)

    def test_charts_with_no_value_axis_to_name_are_not_said(self) -> None:
        self.assertEqual([], said(page({"kind": "column", "bare": True})))
        self.assertEqual([], said(page({"kind": "strip"})))
        self.assertEqual([], said(page({"kind": "scatter"})))
        self.assertEqual([], said(page({"kind": "pie"})))
        self.assertEqual([], said(page({"kind": "donut"})))

    def test_a_histogram_names_the_count_up_and_the_measure_across(self) -> None:
        self.assertEqual([], said(page({"kind": "histogram", "y": "People", "x": "Age (years)"})))
        for chart, key in (({"kind": "histogram", "x": "Age (years)"}, "the value axis in `y`"),
                           ({"kind": "histogram", "y": "People"}, "the category axis in `x`")):
            with self.subTest(chart):
                found = unnamed_axis.run(SimpleNamespace(entries=[page(chart)]), None, {})
                self.assertEqual(1, len(found))
                self.assertIn(key, found[0].why)

    def test_a_bubble_chart_and_a_radar_are_not_said_for_their_own_reasons(self) -> None:
        """A bubble chart cannot be built without `x` and `y` (= the type stops it, as for a scatter), and a radar's
        axes are its rings and its spokes' names: the type refuses `x` and `y`, so the check would ask for a key
        that cannot be written."""
        self.assertEqual([], said(page({"kind": "bubble"})))
        self.assertEqual([], said(page({"kind": "radar"})))

    def test_a_chart_in_a_cell_is_said_once_for_each_chart_on_its_page(self) -> None:
        cells = {"type": "compose", "title": "Two charts",
                 "rows": [{"cells": [{"chart": {**COUNTS, "kind": "column"}},
                                     {"chart": {**COUNTS, "kind": "bar", "x": "Count", "y": "Group"}},
                                     {"chart": {**COUNTS, "kind": "line"}}]}]}
        self.assertEqual([(1, "unnamed_axis"), (1, "unnamed_axis")],
                         said(SimpleNamespace(kind="declare", data=cells)))

    def test_a_page_that_is_copied_and_a_page_with_no_chart_are_not_read(self) -> None:
        self.assertEqual([], said(page({"kind": "column"}, kind="copy"), page()))

    def test_the_page_is_counted_in_the_order_of_the_manifest(self) -> None:
        self.assertEqual([(2, "unnamed_axis")], said(page({"kind": "column", "y": "n", "x": "g"}), page({"kind": "column"})))

    def test_a_project_may_switch_it_off(self) -> None:
        self.assertEqual([], said(page({"kind": "column"}), config={"unnamed_axis": False}))

    def test_it_runs_with_the_other_checks_of_a_manifest(self) -> None:
        self.assertIn(unnamed_axis, DECLARED)


if __name__ == "__main__":
    unittest.main()
