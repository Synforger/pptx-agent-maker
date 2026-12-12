"""A grid in a cell of the page's grid, and backdrops that cover rows of a page written in rows.

中の格子は、外のマスが寄せた枠をそのまま割り (= 寄せ幅 0。背景の有る升のマスだけは背景の縁から寄せる)、中のマスの
`id`・凡例も頁の格子と同じに扱われ、入れ子は 2 段まで。段の背景 (`from`・`to`) は覆う段を背景の四方から `gap_m` の半分だけ内へ寄せ、背景をマスより
先に描き、格子の頁の背景の書き方 (`at`・`span`) とは混ざらない。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import box_of, build  # noqa: E402

from pptx_agent_maker.layout.geometry import Rect, cm  # noqa: E402
from pptx_agent_maker.layout.parts.page import Page  # noqa: E402
from pptx_agent_maker.layout.tokens import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.types.core.read import Spec  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402
from pptx_agent_maker.layout.types.core.rows import GRID_INSET, stack  # noqa: E402

#: 頁の格子のマスの中身を寄せる幅 (= 頁の格子の決まり。段の背景の寄せ幅も同じ)
INSET = round(DEFAULT.spacing.gap_m * GRID_INSET)


def card(heading: str, **more) -> dict:
    return {"card": {"heading": heading, "body": "a few words"}, **more}


def grid_page(*cells, columns=(1, 2), rows=(1,)) -> object:
    return build({"type": "compose", "title": "A page", "grid": {"columns": list(columns), "rows": list(rows)},
                  "cells": [{"at": [1, 1], "figure": "dot.png"}, *cells]})


def inner(*cells, columns=(1, 1), rows=(1, 1), **more) -> dict:
    return {"at": [1, 2], "grid": {"columns": list(columns), "rows": list(rows)}, "cells": list(cells), **more}


def rows_page(*backdrops, rows=None) -> object:
    written = rows or [{"cells": [card("Top")]}, {"cells": [card("One"), card("Two")]}, {"cells": [card("Three")]},
                       {"cells": [{"figure": "dot.png"}], "weight": 1}]
    return build({"type": "compose", "title": "A page", "rows": written, "backdrops": list(backdrops)})


def refused(test: unittest.TestCase, built) -> str:
    with test.assertRaises(PageTypeError) as raised:
        built()
    return str(raised.exception)


class AGridInACellOfAGrid(unittest.TestCase):
    def test_it_divides_the_cell_as_the_outer_grid_left_it_with_no_room_kept_again(self):
        alone = grid_page(card("Alone", at=[1, 2]))
        nested = grid_page(inner(card("Inside", at=[1, 1]), columns=(1,), rows=(1,)))
        self.assertEqual(box_of(alone, "Alone").rect, box_of(nested, "Inside").rect)

    def test_its_cells_stand_side_by_side_with_the_gaps_of_a_grid(self):
        built = grid_page(inner(card("A", at=[1, 1]), card("B", at=[1, 2]), card("C", at=[2, 1], span=[1, 2])))
        a, b, c = (box_of(built, name).rect for name in "ABC")
        self.assertEqual((DEFAULT.spacing.gap_x, DEFAULT.spacing.gap_y, a.left, b.right),
                         (b.left - a.right, c.top - a.bottom, c.left, c.right))

    def test_its_backdrops_lie_under_its_cells_and_the_cells_on_them_stand_off_their_edges(self):
        built = grid_page(inner(card("A", at=[1, 1]), card("C", at=[2, 1], span=[1, 2]),
                                backdrops=[{"at": [2, 1], "span": [1, 2]}]))
        elements = built.build()
        backdrop = next(index for index, element in enumerate(elements) if element.kind == "backdrop")
        self.assertLess(backdrop, elements.index(box_of(built, "C")))
        self.assertEqual(elements[backdrop].rect.inset(INSET), box_of(built, "C").rect)

    def test_a_cell_on_no_backdrop_keeps_to_the_edge_of_the_outer_cell(self):
        # 背景の有る中の格子でも、背景の無い升のマスは寄せない (= 外のマスの枠と揃う)
        plain = grid_page(inner(card("A", at=[1, 1]), card("C", at=[2, 1], span=[1, 2])))
        backed = grid_page(inner(card("A", at=[1, 1]), card("C", at=[2, 1], span=[1, 2]),
                                 backdrops=[{"at": [2, 1], "span": [1, 2]}]))
        self.assertEqual(box_of(plain, "A").rect, box_of(backed, "A").rect)

    def test_an_arrow_ends_on_a_cell_inside_it(self):
        built = build({"type": "compose", "title": "A page", "grid": {"columns": [1, 2], "rows": [1]},
                       "cells": [{"at": [1, 1], **card("Out"), "id": "out"},
                                 inner({"at": [1, 1], **card("In"), "id": "in"}, {"at": [2, 1], "figure": "dot.png"},
                                       columns=(1,))],
                       "links": [{"from": "out", "to": "in"}]})
        (arrow,) = [element for element in built.build() if getattr(element, "arrow", False)]
        self.assertEqual(box_of(built, "In").rect.left, arrow.end[0])

    def test_a_legend_cell_inside_it_counts_as_the_page_s_legend(self):
        said = refused(self, lambda: build({
            "type": "compose", "title": "A page", "grid": {"columns": [1, 2], "rows": [1]},
            "cells": [{"at": [1, 1], "legend": True}, inner({"at": [1, 1], "legend": True}, columns=(1,), rows=(1,))]}))
        self.assertIn("two cells hold the legend", said)


class WhereAGridMayNotStand(unittest.TestCase):
    def test_a_grid_in_a_grid_in_a_grid_is_refused(self):
        deep = inner({"at": [1, 1], "grid": {"columns": [1], "rows": [1]}, "cells": [card("x", at=[1, 1])]},
                     columns=(1,), rows=(1,))
        self.assertIn("grids nest two deep at most", refused(self, lambda: grid_page(deep)))

    def test_a_grid_in_a_cell_of_rows_is_laid_on_the_whole_cell(self):
        page = rows_page(rows=[{"weight": 1, "cells": [{"grid": {"columns": [1], "rows": [1]},
                                                         "cells": [card("x", at=[1, 1])]}]}, {"cells": [{"figure": "dot.png"}]}])
        (box,) = [e for e in page.build() if e.kind == "box"]
        self.assertEqual(box.rect.left, page.body.left)
        self.assertEqual(box.rect.right, page.body.right)

    def test_a_grid_laid_over_a_part_is_refused(self):
        layer = {"at": [0, 0], "height": 0.5, "grid": {"columns": [1], "rows": [1]}, "cells": [card("x", at=[1, 1])]}
        said = refused(self, lambda: grid_page(card("Under", at=[1, 2], layers=[layer])))
        self.assertIn("a `grid` is laid over a part", said)

    def test_a_grid_with_no_cells_is_refused(self):
        said = refused(self, lambda: grid_page({"at": [1, 2], "grid": {"columns": [1], "rows": [1]}}))
        self.assertIn("is filled by its `cells`", said)

    def test_what_a_cell_inside_says_names_the_outer_cell_first(self):
        said = refused(self, lambda: grid_page(inner(card("A", at=[1, 1]), card("B", at=[1, 1]))))
        self.assertIn("compose: cell 2: cell 2 and cell 1 both cover row 1, column 1", said)


class BackdropsOverRows(unittest.TestCase):
    def test_the_rows_it_covers_are_kept_off_its_edges_by_half_the_gap_between_boxes(self):
        built = rows_page({"from": 2, "to": 3})
        band = next(element for element in built.build() if element.kind == "backdrop").rect
        one, three = box_of(built, "One").rect, box_of(built, "Three").rect
        self.assertEqual((band.left + INSET, band.top + INSET, band.right - INSET, band.bottom - INSET),
                         (one.left, one.top, three.right, three.bottom))

    def test_it_is_drawn_before_the_cells_and_a_row_it_does_not_cover_keeps_its_width(self):
        built = rows_page({"from": 2, "to": 2})
        elements = built.build()
        backdrop = next(index for index, element in enumerate(elements) if element.kind == "backdrop")
        self.assertLess(backdrop, elements.index(box_of(built, "Top")))
        self.assertEqual(box_of(rows_page(), "Top").rect.width, box_of(built, "Top").rect.width)

    def test_the_room_kept_round_its_rows_is_taken_from_the_rows_that_share_the_rest(self):
        # 背景の上下の寄せ幅も高さに数える (= 残りを分け合う段が、その分だけ低くなり、最後の段は本体の下端で終わる)
        laid: list = []
        area = Rect(0, 0, cm(20), cm(12))
        rows = [{"cells": [card("One")]}, {"cells": [card("Two")]}, {"cells": [{"text": "the rest"}], "weight": 1}]
        stack(Page("A page", DEFAULT), Spec({}, None, None, DEFAULT), rows, area, "compose", laid,
              backdrops=[{"from": 1, "to": 2}])
        self.assertEqual(area.bottom, laid[-1].rect.bottom)

    def test_a_page_without_backdrops_is_laid_as_before(self):
        plain = build({"type": "compose", "title": "A page", "rows": [{"cells": [card("One")]},
                                                                      {"cells": [{"figure": "dot.png"}], "weight": 1}]})
        self.assertEqual(box_of(plain, "One").rect, box_of(rows_page(rows=[{"cells": [card("One")]},
                                                                            {"cells": [{"figure": "dot.png"}],
                                                                             "weight": 1}]), "One").rect)

    def test_rows_it_cannot_cover_are_refused(self):
        for written in ({"from": 3, "to": 5}, {"from": 2, "to": 1}, {"from": 0, "to": 1}, {"from": 1}):
            with self.subTest(written=written):
                self.assertIn("`from` and `to` are the first and the last row", refused(self, lambda: rows_page(written)))

    def test_two_backdrops_on_one_row_are_refused(self):
        said = refused(self, lambda: rows_page({"from": 1, "to": 2}, {"from": 2, "to": 3}))
        self.assertIn("backdrop 2 and backdrop 1 both cover row 2", said)

    def test_the_two_ways_to_write_a_backdrop_do_not_mix(self):
        on_rows = refused(self, lambda: rows_page({"at": [1, 1], "span": [1, 1]}))
        on_grid = refused(self, lambda: build({"type": "compose", "title": "A page", "grid": {"columns": [1], "rows": [1]},
                                               "cells": [{"at": [1, 1], "figure": "dot.png"}],
                                               "backdrops": [{"from": 1, "to": 1}]}))
        self.assertIn("`at` and `span` cover the squares of a page written as a `grid`", on_rows)
        self.assertIn("`from` and `to` cover the rows of a page written in rows", on_grid)


if __name__ == "__main__":
    unittest.main()
