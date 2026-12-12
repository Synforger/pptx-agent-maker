"""A heatmap: a grid of cells, each as deep as its value over the whole table, with a key that says what the ends are.

見張るのは、格子が行と列の数どおりに揃うこと、色の深さが宣言の値の位置 (= 表全体の最小から最大まで) に合うこと、凡例が両端の値を言うこと、
数字が地の上で読めること、収まらない格子と読まないキーが止まること。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from support.drawn import PALETTE, PageFullError, drawn, refused  # noqa: E402

DAYS = ["Mon", "Tue", "Wed"]
ROWS = [{"name": "Morning", "values": [10, 20, 30]}, {"name": "Noon", "values": [40, 50, 60]},
        {"name": "Night", "values": [0, 5, 100]}]
HEAT = {"kind": "heatmap", "categories": DAYS, "series": ROWS}
KEY = 5


def cells(chart: dict = HEAT):
    """The polygons of the grid (= the key's swatches come after them) and all the words."""
    polygons, words = drawn(chart)
    count = len(chart["series"]) * len(chart["categories"])
    return polygons[:count], polygons[count:], words


def share(colour: str) -> float:
    """How far a colour is from the faint ground to the accent (= 0 to 1), read from its red channel."""
    red = lambda hexed: int(hexed[:2], 16)  # noqa: E731
    return (red(colour) - red(PALETTE.wash)) / (red(PALETTE.accent) - red(PALETTE.wash))


class TheGrid(unittest.TestCase):

    def test_there_is_a_cell_for_each_row_and_column_and_a_swatch_for_each_step_of_the_key(self) -> None:
        grid, key, _words = cells()
        self.assertEqual((9, KEY), (len(grid), len(key)))

    def test_the_cells_stand_in_rows_and_columns_of_one_size(self) -> None:
        grid, _key, _words = cells()
        self.assertEqual({(c.rect.width, c.rect.height) for c in grid}, {(grid[0].rect.width, grid[0].rect.height)})
        self.assertEqual([1, 1, 1], [len({c.rect.top for c in grid[row * 3:row * 3 + 3]}) for row in range(3)])
        self.assertEqual([1, 1, 1], [len({c.rect.left for c in grid[column::3]}) for column in range(3)])
        self.assertEqual(3, len({c.rect.top for c in grid}))

    def test_the_names_stand_at_the_left_and_above(self) -> None:
        grid, _key, words = cells()
        rows = [w for w in words if w.text in ("Morning", "Noon", "Night")]
        heads = [w for w in words if w.text in DAYS]
        for name, cell in zip(rows, grid[::3]):
            self.assertEqual((cell.rect.top, cell.rect.height), (name.rect.top, name.rect.height))
            self.assertLessEqual(name.rect.right, cell.rect.left)
        for name, cell in zip(heads, grid[:3]):
            self.assertEqual((cell.rect.left, cell.rect.width), (name.rect.left, name.rect.width))
            self.assertLessEqual(name.rect.bottom, cell.rect.top)


class TheDepth(unittest.TestCase):

    def test_a_cell_is_as_deep_as_its_place_between_the_smallest_and_the_largest_of_the_whole_table(self) -> None:
        grid, _key, _words = cells()
        values = [value for row in ROWS for value in row["values"]]
        for cell, value in zip(grid, values):
            with self.subTest(value=value):
                self.assertAlmostEqual(value / 100, share(cell.colour), delta=0.01)

    def test_the_smallest_is_the_faint_ground_and_the_largest_the_accent(self) -> None:
        grid, _key, _words = cells()
        self.assertEqual(PALETTE.wash, grid[6].colour)
        self.assertEqual(PALETTE.accent, grid[8].colour)

    def test_the_smallest_is_the_faint_ground_even_when_it_is_far_above_zero(self) -> None:
        grid, _key, _words = cells(HEAT | {"series": [{"name": "A", "values": [100, 150, 200]}]})
        self.assertEqual([PALETTE.wash, PALETTE.accent], [grid[0].colour, grid[2].colour])

    def test_the_cells_are_cut_from_each_other_by_a_line_of_the_paper(self) -> None:
        grid, _key, _words = cells()
        self.assertEqual({PALETTE.paper}, {c.outline for c in grid})

    def test_a_row_of_small_values_is_pale_even_beside_a_row_of_large_ones(self) -> None:
        grid, _key, _words = cells()
        self.assertLess(share(grid[2].colour), share(grid[3].colour))

    def test_when_every_value_is_alike_every_cell_is_the_accent(self) -> None:
        flat = HEAT | {"series": [{"name": "A", "values": [7, 7, 7]}]}
        grid, _key, _words = cells(flat)
        self.assertEqual({PALETTE.accent}, {c.colour for c in grid})

    def test_the_key_runs_from_the_faint_ground_to_the_accent_and_names_its_ends(self) -> None:
        _grid, key, words = cells(HEAT | {"unit": "x"})
        self.assertEqual([PALETTE.wash, PALETTE.accent], [key[0].colour, key[-1].colour])
        self.assertEqual([round(share(k.colour), 2) for k in key], sorted(round(share(k.colour), 2) for k in key))
        self.assertEqual(["0x", "100x"], [w.text for w in words if w.kind == "label"])

    def test_the_figures_stand_in_the_cells_in_the_colour_that_reads_on_them(self) -> None:
        grid, _key, words = cells()
        figures = [w for w in words if w.text.isdigit() and w.kind == "diagram_text"]
        self.assertEqual(9, len(figures))
        for cell, figure in zip(grid, figures):
            with self.subTest(figure=figure.text):
                self.assertEqual(PALETTE.words_on(cell.colour, figure.size), figure.colour)
                self.assertEqual(cell.rect, figure.rect)

    def test_without_labels_the_cells_carry_no_figures_but_the_key_stays(self) -> None:
        grid, key, words = cells(HEAT | {"labels": False})
        self.assertEqual((9, KEY), (len(grid), len(key)))
        self.assertEqual([], [w for w in words if w.text.isdigit() and w.kind == "diagram_text"])
        self.assertEqual(2, len([w for w in words if w.kind == "label"]))


class WhatIsRefused(unittest.TestCase):

    def test_a_heatmap_has_no_highlight_for_its_colours_are_the_values(self) -> None:
        self.assertIn("highlight", refused(HEAT | {"highlight": "Mon"}))

    def test_a_series_does_not_carry_a_colour_of_its_own(self) -> None:
        rows = [ROWS[0] | {"tone": "good"}]
        self.assertIn("tone", refused(HEAT | {"series": rows}))

    def test_a_row_has_a_number_for_each_column(self) -> None:
        self.assertIn("one number", refused(HEAT | {"series": [{"name": "A", "values": [1, 2]}]}))

    def test_cells_too_small_for_their_figures_stop_the_page(self) -> None:
        many = [{"name": f"Row {n}", "values": [1234567.5] * 3} for n in range(40)]
        refused(HEAT | {"series": many}, PageFullError)

    def test_a_column_too_narrow_for_its_name_stops_the_page(self) -> None:
        names = [f"A name that is long {n}" for n in range(14)]
        refused(HEAT | {"categories": names, "series": [{"name": "A", "values": [1] * 14}], "labels": False}, PageFullError)


if __name__ == "__main__":
    unittest.main()
