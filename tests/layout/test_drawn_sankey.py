"""A sankey: nodes in columns joined by ribbons as thick as the flow; a name written as a series and as a category is one node.

見張るのは、節の高さと帯の太さが宣言の流れの量に同じ尺度で合うこと、帯が出る節の右端から入る節の左端までを結ぶこと、列の決まり (= 流れの向きに
1 列ずつ、出ない節は最後の列)、目立たせる節に触れる帯だけが差し色の薄い色なこと、負の値・自分へ戻る流れ・輪・収まらない節が止まること。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from support.drawn import PALETTE, PageFullError, body, drawn, refused  # noqa: E402

from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.types.bodies.chart.drawn.read import mix  # noqa: E402

WIDE = DEFAULT.spacing.gap_m
#: Budget → Search 50 and Social 30; Search → Sign-ups 32 and Lost 18; Social → Sign-ups 9 and Lost 21
SANKEY = {"kind": "sankey", "categories": ["Search", "Social", "Sign-ups", "Lost"],
          "series": [{"name": "Budget", "values": [50, 30, 0, 0]}, {"name": "Search", "values": [0, 0, 32, 18]},
                     {"name": "Social", "values": [0, 0, 9, 21]}]}
FLOWS = {("Budget", "Search"): 50, ("Budget", "Social"): 30, ("Search", "Sign-ups"): 32, ("Search", "Lost"): 18,
         ("Social", "Sign-ups"): 9, ("Social", "Lost"): 21}


class Sankey:
    """A built sankey: its nodes by name, and its ribbons by the pair they join."""

    def __init__(self, chart: dict = SANKEY) -> None:
        polygons, self.words = drawn(chart)
        nodes = [p for p in polygons if len(p.points) == 4 and p.rect.width == WIDE]
        self.ribbons = [p for p in polygons if len(p.points) > 4]
        titled = {w.text.split("\n")[0]: w for w in self.words}
        self.node = {}
        for polygon in nodes:
            name = next(n for n, w in titled.items()
                        if w.rect.top <= polygon.rect.top + polygon.rect.height / 2 <= w.rect.bottom
                        and (abs(w.rect.left - polygon.rect.right) < 2 * WIDE or abs(w.rect.right - polygon.rect.left) < 2 * WIDE))
            self.node[name] = polygon
        self.by_pair = {}
        for ribbon in self.ribbons:
            start, finish = ribbon.points[0], ribbon.points[len(ribbon.points) // 2 - 1]
            source = next(n for n, p in self.node.items() if p.rect.right == start[0] and p.rect.top <= start[1] <= p.rect.bottom)
            target = next(n for n, p in self.node.items() if p.rect.left == finish[0] and p.rect.top <= finish[1] <= p.rect.bottom)
            self.by_pair[(source, target)] = ribbon

    @staticmethod
    def thick(ribbon) -> int:
        return ribbon.points[-1][1] - ribbon.points[0][1]


class TheSizesAreTheFlows(unittest.TestCase):

    def test_there_is_a_node_for_each_name_and_a_ribbon_for_each_flow_above_nothing(self) -> None:
        sankey = Sankey()
        self.assertEqual({"Budget", "Search", "Social", "Sign-ups", "Lost"}, set(sankey.node))
        self.assertEqual(set(FLOWS), set(sankey.by_pair))

    def test_a_ribbons_thickness_is_its_flow_at_one_scale_for_every_ribbon(self) -> None:
        sankey = Sankey()
        scales = {pair: sankey.thick(ribbon) / FLOWS[pair] for pair, ribbon in sankey.by_pair.items()}
        for pair, scale in scales.items():
            with self.subTest(pair=pair):
                self.assertAlmostEqual(scales[("Budget", "Search")], scale, delta=scale * 0.01)

    def test_a_nodes_height_is_what_flows_through_it_at_that_scale(self) -> None:
        sankey = Sankey()
        scale = sankey.thick(sankey.by_pair[("Budget", "Search")]) / 50
        through = {"Budget": 80, "Search": 50, "Social": 30, "Sign-ups": 41, "Lost": 39}
        for name, amount in through.items():
            with self.subTest(node=name):
                self.assertAlmostEqual(amount * scale, sankey.node[name].rect.height, delta=2)

    def test_every_node_stands_inside_the_room_and_the_fullest_column_fills_it(self) -> None:
        room = body({"kind": "treemap", "categories": ["A"], "series": [{"name": "S", "values": [1]}]})
        nodes = Sankey().node.values()
        self.assertGreaterEqual(min(n.rect.top for n in nodes), room.top)
        self.assertLessEqual(max(n.rect.bottom for n in nodes), room.bottom)
        extents = [max(n.rect.bottom for n in nodes if n.rect.left == left) - min(n.rect.top for n in nodes if n.rect.left == left)
                   for left in {n.rect.left for n in nodes}]
        self.assertAlmostEqual(room.height, max(extents), delta=3)

    def test_ribbons_that_go_to_nodes_further_up_leave_their_node_higher(self) -> None:
        sankey = Sankey()
        for name in sankey.node:
            leaving = sorted((r.points[0][1], sankey.node[b].rect.top) for (a, b), r in sankey.by_pair.items() if a == name)
            self.assertEqual(sorted(tops for _start, tops in leaving), [tops for _start, tops in leaving])

    def test_a_ribbon_runs_from_the_right_edge_of_its_node_to_the_left_edge_of_the_next(self) -> None:
        sankey = Sankey()
        for (source, target), ribbon in sankey.by_pair.items():
            with self.subTest(flow=(source, target)):
                self.assertEqual(sankey.node[source].rect.right, ribbon.rect.left)
                self.assertEqual(sankey.node[target].rect.left, ribbon.rect.right)

    def test_the_ribbons_leave_and_enter_a_node_without_overlapping_each_other_at_it(self) -> None:
        sankey = Sankey()
        for name in sankey.node:
            leaving = sorted((r.points[0][1], r.points[-1][1]) for (a, _b), r in sankey.by_pair.items() if a == name)
            for (_top, bottom), (top, _bottom) in zip(leaving, leaving[1:]):
                self.assertLessEqual(bottom, top)

    def test_a_ribbon_leaves_its_node_level(self) -> None:
        ribbon = Sankey().by_pair[("Budget", "Search")]
        first, second = ribbon.points[0], ribbon.points[1]
        self.assertLessEqual(abs(second[1] - first[1]), 0.03 * abs(ribbon.points[len(ribbon.points) // 2 - 1][1] - first[1]) + 2)


class TheColumns(unittest.TestCase):

    def test_a_flow_moves_one_column_to_the_right_and_a_name_in_both_places_is_one_node(self) -> None:
        sankey = Sankey()
        lefts = {name: node.rect.left for name, node in sankey.node.items()}
        self.assertLess(lefts["Budget"], lefts["Search"])
        self.assertEqual(lefts["Search"], lefts["Social"])
        self.assertLess(lefts["Search"], lefts["Sign-ups"])
        self.assertEqual(lefts["Sign-ups"], lefts["Lost"])

    def test_a_node_nothing_leaves_stands_in_the_last_column_even_if_it_is_reached_early(self) -> None:
        chart = {"kind": "sankey", "categories": ["B", "C", "D"],
                 "series": [{"name": "A", "values": [10, 10, 0]}, {"name": "C", "values": [0, 0, 10]}]}
        sankey = Sankey(chart)
        self.assertEqual(sankey.node["D"].rect.left, sankey.node["B"].rect.left)
        self.assertLess(sankey.node["C"].rect.left, sankey.node["B"].rect.left)

    def test_the_nodes_of_a_column_stand_one_over_another_in_the_order_written(self) -> None:
        sankey = Sankey()
        self.assertLess(sankey.node["Search"].rect.top, sankey.node["Social"].rect.top)
        self.assertLess(sankey.node["Sign-ups"].rect.top, sankey.node["Lost"].rect.top)


class TheLookAndTheWords(unittest.TestCase):

    def test_with_no_highlight_every_node_and_ribbon_is_grey(self) -> None:
        sankey = Sankey()
        self.assertEqual({PALETTE.muted}, {n.colour for n in sankey.node.values()})
        self.assertEqual({mix(PALETTE.muted, PALETTE.paper, 0.7)}, {r.colour for r in sankey.ribbons})

    def test_the_node_named_is_the_accent_and_so_are_the_ribbons_that_touch_it_in_a_pale_tint(self) -> None:
        sankey = Sankey(SANKEY | {"highlight": "Sign-ups"})
        self.assertEqual("Sign-ups", next(n for n, p in sankey.node.items() if p.colour == PALETTE.accent))
        pale = mix(PALETTE.accent, PALETTE.paper, 0.7)
        self.assertEqual({("Search", "Sign-ups"), ("Social", "Sign-ups")},
                         {pair for pair, r in sankey.by_pair.items() if r.colour == pale})

    def test_the_ribbons_that_touch_the_highlight_are_drawn_last_so_nothing_covers_them(self) -> None:
        polygons, _words = drawn(SANKEY | {"highlight": "Sign-ups"})
        pale = mix(PALETTE.accent, PALETTE.paper, 0.7)
        ribbons = [p.colour for p in polygons if len(p.points) > 4]
        self.assertEqual([pale, pale], ribbons[-2:])

    def test_each_node_carries_its_name_and_what_flows_through_it(self) -> None:
        sankey = Sankey(SANKEY | {"unit": "k"})
        self.assertEqual({"Budget\n80k", "Search\n50k", "Social\n30k", "Sign-ups\n41k", "Lost\n39k"},
                         {w.text for w in sankey.words})

    def test_the_first_columns_names_stand_at_the_left_and_the_others_at_the_right(self) -> None:
        sankey = Sankey()
        words = {w.text.split("\n")[0]: w for w in sankey.words}
        self.assertLessEqual(words["Budget"].rect.right, sankey.node["Budget"].rect.left)
        for name in ("Search", "Social", "Sign-ups", "Lost"):
            self.assertGreaterEqual(words[name].rect.left, sankey.node[name].rect.right)

    def test_without_labels_a_node_carries_its_name_alone(self) -> None:
        sankey = Sankey(SANKEY | {"labels": False})
        self.assertEqual({"Budget", "Search", "Social", "Sign-ups", "Lost"}, {w.text for w in sankey.words})


class WhatIsRefused(unittest.TestCase):

    def test_a_flow_below_nothing(self) -> None:
        series = [{"name": "Budget", "values": [50, -1, 0, 0]}, *SANKEY["series"][1:]]
        self.assertIn("'Social'", refused(SANKEY | {"series": series}))

    def test_a_node_that_flows_into_itself(self) -> None:
        series = [{"name": "Search", "values": [5, 0, 0, 0]}]
        self.assertIn("into itself", refused(SANKEY | {"series": series}))

    def test_flows_that_go_round_in_a_circle(self) -> None:
        chart = {"kind": "sankey", "categories": ["B", "A"], "series": [{"name": "A", "values": [5, 0]}, {"name": "B", "values": [0, 5]}]}
        self.assertIn("circle", refused(chart))

    def test_a_table_of_nothing(self) -> None:
        series = [{"name": "Budget", "values": [0, 0, 0, 0]}]
        self.assertIn("every flow is 0", refused(SANKEY | {"series": series}))

    def test_a_highlight_names_a_node(self) -> None:
        self.assertIn("Refunds", refused(SANKEY | {"highlight": "Refunds"}))

    def test_a_series_does_not_carry_a_colour_of_its_own(self) -> None:
        series = [SANKEY["series"][0] | {"tone": "good"}, *SANKEY["series"][1:]]
        self.assertIn("tone", refused(SANKEY | {"series": series}))

    def test_nodes_too_many_for_the_height_stop_the_page(self) -> None:
        many = [f"Target {n}" for n in range(30)]
        chart = {"kind": "sankey", "categories": many, "series": [{"name": "Source", "values": [1] * 30}]}
        self.assertIn("no height", refused(chart, PageFullError))

    def test_a_node_too_small_for_its_name_stops_the_page_and_says_how_to_go_on(self) -> None:
        chart = {"kind": "sankey", "categories": ["Big", "Tiny"], "series": [{"name": "Source", "values": [10000, 1]}]}
        self.assertIn("labels = false", refused(chart, PageFullError))


if __name__ == "__main__":
    unittest.main()
