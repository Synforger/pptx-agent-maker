"""A treemap: each category is a rectangle whose area is its share, laid out as near squares, with its name and its figure in it.

見張るのは、四角の面積が宣言の値の割合に合うこと、四角が枠を隙間も重なりもなく埋めること、最大の四角が左上に立つこと、目立たせる 1 つだけが
差し色なこと、名前の収まらない四角と値の書き方の誤りが止まること。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from support.drawn import PALETTE, PageFullError, area, drawn, refused  # noqa: E402

from pptx_agent_maker.layout.geometry import Rect  # noqa: E402
from pptx_agent_maker.layout.types.bodies.chart.drawn.treemap import squarify  # noqa: E402

NAMES = ["Kanto", "Kansai", "Chubu", "Kyushu", "Tohoku", "Hokkaido", "Shikoku"]
VALUES = [420, 260, 180, 120, 90, 60, 30]
SALES = {"kind": "treemap", "categories": NAMES, "series": [{"name": "Sales", "values": VALUES}], "unit": " M"}


class TheTilesAreTheShares(unittest.TestCase):

    def test_each_tiles_area_is_its_share_of_the_whole(self) -> None:
        tiles, _words = drawn(SALES)
        whole = sum(area(tile) for tile in tiles)
        for tile, value in zip(tiles, sorted(VALUES, reverse=True)):
            with self.subTest(value=value):
                self.assertAlmostEqual(value / sum(VALUES), area(tile) / whole, delta=0.002)

    def test_the_tiles_fill_the_room_with_no_gap_and_no_overlap(self) -> None:
        tiles, _words = drawn(SALES)
        room = Rect(min(t.rect.left for t in tiles), min(t.rect.top for t in tiles),
                    max(t.rect.right for t in tiles) - min(t.rect.left for t in tiles),
                    max(t.rect.bottom for t in tiles) - min(t.rect.top for t in tiles))
        self.assertEqual(room.width * room.height, sum(area(t) for t in tiles))
        for number, tile in enumerate(tiles):
            for other in tiles[number + 1:]:
                self.assertFalse(tile.rect.overlaps(other.rect), f"{tile.rect} and {other.rect} overlap")

    def test_the_largest_stands_at_the_top_left_and_the_rest_follow_in_size(self) -> None:
        room = Rect(0, 0, 1600, 900)
        tiles = squarify([420, 260, 180, 120, 90, 60, 30], room)
        self.assertEqual((0, 0), (tiles[0].left, tiles[0].top))
        self.assertEqual([420, 260, 180, 120, 90, 60, 30],
                         sorted((round(t.width * t.height * 1160 / (room.width * room.height)) for t in tiles),
                                reverse=True))

    def test_the_tiles_are_laid_as_near_squares_as_the_shares_allow(self) -> None:
        tiles = squarify([1] * 12, Rect(0, 0, 1600, 900))
        for tile in tiles:
            self.assertLess(max(tile.width / tile.height, tile.height / tile.width), 2.0, str(tile))


class TheLook(unittest.TestCase):

    def test_the_one_named_stands_in_the_accent_and_the_rest_are_grey(self) -> None:
        tiles, _words = drawn(SALES | {"highlight": "Kansai"})
        self.assertEqual([PALETTE.accent], [t.colour for t in tiles if t.colour == PALETTE.accent])
        self.assertEqual(PALETTE.accent, tiles[1].colour, "Kansai is the second largest")

    def test_without_a_highlight_the_first_category_stands_out(self) -> None:
        tiles, _words = drawn(SALES)
        self.assertEqual(PALETTE.accent, tiles[0].colour)

    def test_the_tiles_are_cut_from_each_other_by_a_line_of_the_paper(self) -> None:
        tiles, _words = drawn(SALES)
        self.assertEqual({PALETTE.paper}, {t.outline for t in tiles})

    def test_the_words_on_a_tile_are_the_colour_that_reads_on_it(self) -> None:
        tiles, words = drawn(SALES)
        for tile, word in zip(tiles, words):
            with self.subTest(tile=word.text):
                self.assertEqual(PALETTE.words_on(tile.colour, word.size), word.colour)

    def test_a_tile_carries_its_name_and_its_figure(self) -> None:
        _tiles, words = drawn(SALES)
        self.assertIn("Kanto\n420 M", [w.text for w in words])

    def test_without_labels_the_tiles_carry_their_names_alone(self) -> None:
        _tiles, words = drawn(SALES | {"labels": False})
        self.assertEqual(sorted(NAMES), sorted(w.text for w in words))

    def test_a_tile_too_narrow_for_its_figure_keeps_its_name(self) -> None:
        """The figure's digits are wider than the name, so a tile that holds the name alone cannot hold it."""
        chart = SALES | {"categories": ["Big", "Large", "Tiny"], "series": [{"name": "S", "values": [1000, 1000, 100]}],
                         "unit": "000"}
        _tiles, words = drawn(chart)
        self.assertIn("Tiny", [w.text for w in words])
        self.assertNotIn("Tiny\n100000", [w.text for w in words])
        self.assertIn("Big\n1,000000", [w.text for w in words])


class WhatIsRefused(unittest.TestCase):

    def test_a_value_of_nothing_has_no_area(self) -> None:
        self.assertIn("Kyushu", refused(SALES | {"series": [{"name": "Sales", "values": VALUES[:3] + [0] + VALUES[4:]}]}))

    def test_a_treemap_is_one_series(self) -> None:
        two = [{"name": "A", "values": VALUES}, {"name": "B", "values": VALUES}]
        self.assertIn("1 series", refused(SALES | {"series": two}))

    def test_a_series_does_not_carry_a_colour_of_its_own(self) -> None:
        self.assertIn("tone", refused(SALES | {"series": [{"name": "Sales", "values": VALUES, "tone": "accent"}]}))

    def test_a_chart_key_that_a_treemap_does_not_read_is_named(self) -> None:
        self.assertIn("scale", refused(SALES | {"scale": {"from": 0, "to": 1, "step": 1}}))

    def test_a_highlight_names_a_category(self) -> None:
        self.assertIn("Osaka", refused(SALES | {"highlight": "Osaka"}))

    def test_a_tile_with_no_room_for_its_name_stops_the_page(self) -> None:
        many = [f"Category number {n}" for n in range(60)]
        refused(SALES | {"categories": many, "series": [{"name": "S", "values": [1] * 60}]}, PageFullError)


if __name__ == "__main__":
    unittest.main()
