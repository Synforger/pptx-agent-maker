"""Parts laid over the part of a cell (= `layers`): where they stand, how tall they are, what is refused, and the place they carry.

重ねる部品は、下の部品が描いた枠 (= 描いた枠が無い部品はマス) に対する割合で置かれ (`at = [横, 縦]`・`width`)、
高さは部品が測る → 幅から決まる → `height` の順で決まる。枠の外へ出る物・重ねる物どうしの重なり・入れ子は止まる。
重ねた要素は、位置が `layers` を通る (= `rows.0.cells.0.layers.0`)。書き出した pptx の重なりの検査は、その組を数えない
(= 位置を外すと同じ頁が上がることも見て、試験が空振りでないことを確かめる)。
"""

from __future__ import annotations

import dataclasses
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import box_of, build, named  # noqa: E402

from pptx_agent_maker.checks.rules import overlap  # noqa: E402
from pptx_agent_maker.layout.parts.page import Page, PageFullError  # noqa: E402
from pptx_agent_maker.layout.parts.elements import LAYERS_KEY  # noqa: E402
from pptx_agent_maker.layout.tokens import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.types.core.read import Spec  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402
from pptx_agent_maker.layout.types.core.rows import cell_height  # noqa: E402
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402

#: 下に敷くカード (= 字の多い、背の高いカード。重ねる物が入る広さを持つ)
UNDER = {"heading": "Under", "body": "words under the note\n" * 8}
#: 図の規則に掛からないよう、どの頁にも置く絵の段
PICTURE = {"cells": [{"figure": "dot.png"}], "weight": 1}


def compose(cell: dict, *more_rows, **extra):
    return build({"type": "compose", "title": "A page", "rows": [{"cells": [cell]}, *more_rows], **extra})


def over_card(*layers, **extra):
    return compose({"card": UNDER, "layers": list(layers)}, PICTURE, **extra)


def note(at, **more):
    return {"at": at, "card": {"heading": "Over", "body": "a note"}, **more}


def over_box(built):
    """The box a layer drew (= the box whose place runs through `layers`; the box under it holds its heading too)."""
    return next(element for element in built.build() if element.kind == "box" and laid_over(element))


def laid_over(element) -> bool:
    return LAYERS_KEY in element.where.split(".")


def refused(test: unittest.TestCase, error: type, *layers) -> str:
    with test.assertRaises(error) as raised:
        over_card(*layers)
    return str(raised.exception)


class WhereALayerStands(unittest.TestCase):
    def test_at_is_a_share_of_the_frame_the_part_under_it_drew_across_then_down(self):
        built = over_card(note([0.5, 0.25], width=0.4))
        under, over = box_of(built, "Under").rect, over_box(built).rect
        self.assertEqual((under.left + round(under.width * 0.5), under.top + round(under.height * 0.25)),
                         (over.left, over.top))
        self.assertEqual(round(under.width * 0.4), over.width)

    def test_a_layer_that_says_no_width_takes_its_share_of_the_width(self):
        built = over_card(note([0.1, 0.1]))
        # 約束の値 (= 描いた枠の幅の 0.3)。定数と比べると、定数を変えても通る
        self.assertEqual(round(box_of(built, "Under").rect.width * 0.3), over_box(built).rect.width)

    def test_over_a_picture_the_corner_is_the_picture_s_not_its_cell_s(self):
        built = compose({"figure": "wide.png", "layers": [note([0, 0])]})
        picture = next(element for element in built.build() if element.kind == "figure")
        self.assertEqual((picture.rect.left, picture.rect.top), (over_box(built).rect.left, over_box(built).rect.top))

    def test_over_a_table_lower_than_its_cell_the_share_is_of_the_table(self):
        # 表は自分の高さで描かれ、隣の背の高いカードの段より低い (= 描いた枠はマスより低い)
        table = [["Item", "Count"], *[[f"row {number}", str(number)] for number in range(1, 9)]]
        beside = {"card": UNDER | {"body": "words beside the table\n" * 10}}
        built = build({"type": "compose", "title": "A page",
                       "rows": [{"cells": [{"table": table, "layers": [note([0.55, 0.5], width=0.4)]}, beside]}, PICTURE]})
        drawn = next(element for element in built.build() if element.kind == "table").rect
        self.assertEqual(drawn.top + round(drawn.height * 0.5), over_box(built).rect.top)

    def test_the_frame_of_a_part_that_drew_none_is_its_cell(self):
        # 入れ子の段は自分では何も描かない (= 描いた枠を返さない)。枠はマスで、マスの左上は中の最初のカードの左上
        built = compose({"rows": [{"cells": [{"card": UNDER}]}], "layers": [note([0, 0])]}, PICTURE)
        under = box_of(built, "Under").rect
        self.assertEqual((under.left, under.top), (over_box(built).rect.left, over_box(built).rect.top))

    def test_a_cell_inside_a_panel_and_a_cell_of_a_grid_lay_layers_too(self):
        in_panel = compose({"panel": {"heading": "Box", "rows": [{"cells": [{"card": UNDER, "layers": [note([0.5, 0.5])]}]}]}},
                           PICTURE)
        on_grid = build({"type": "compose", "title": "A page", "grid": {"columns": [1, 1], "rows": [1]},
                         "cells": [{"at": [1, 1], "card": UNDER, "layers": [note([0.5, 0.5])]},
                                   {"at": [1, 2], "figure": "dot.png"}]})
        for built in (in_panel, on_grid):
            with self.subTest(built=built):
                self.assertTrue(box_of(built, "Under").rect.contains(over_box(built).rect))


class HowTallALayerIs(unittest.TestCase):
    def test_a_part_of_its_own_words_is_as_tall_as_its_words(self):
        built = over_card(note([0.5, 0.1], width=0.4))
        over = over_box(built).rect
        told = cell_height(Page("A page", DEFAULT), Spec({}, None, None, DEFAULT), note([0, 0]), over.width, "a layer")
        self.assertEqual(told, over.height)

    def test_a_picture_is_as_tall_as_its_width_makes_it(self):
        built = over_card({"at": [0.5, 0.1], "width": 0.2, "figure": "wide.png"})
        picture = next(element for element in built.build() if element.kind == "figure" and laid_over(element))
        self.assertAlmostEqual(picture.rect.width / 4, picture.rect.height, delta=1)

    def test_a_part_that_takes_the_height_it_is_given_takes_its_share_of_the_height(self):
        chart = {"kind": "column", "categories": ["a", "b"], "series": [{"name": "x", "values": [1, 2]}]}
        built = over_card({"at": [0.5, 0.1], "width": 0.4, "height": 0.5, "chart": chart})
        drawn = next(element for element in built.build() if element.kind == "chart")
        self.assertEqual(round(box_of(built, "Under").rect.height * 0.5), drawn.rect.height)


class WhatIsRefused(unittest.TestCase):
    def test_at_written_as_a_grid_cell_is_told_the_order_of_a_figure_s_marks(self):
        said = refused(self, PageTypeError, note([1, 2]))
        self.assertIn("[across, down] from 0 to 1, like a figure's marks — not a grid cell's [row, column]", said)
        self.assertIn("row 1, cell 1, layer 1", said)

    def test_a_layer_with_no_at_is_refused(self):
        self.assertIn("layer 1 has no `at`", refused(self, PageTypeError, {"card": {"heading": "Over"}}))

    def test_a_width_beyond_the_part_under_it_is_refused(self):
        self.assertIn("`width` is a share", refused(self, PageTypeError, note([0, 0], width=1.5)))

    def test_a_height_on_a_part_whose_words_tell_its_height_is_refused(self):
        self.assertIn("leave `height` out", refused(self, PageTypeError, note([0, 0], height=0.2)))

    def test_a_part_that_takes_the_height_it_is_given_needs_a_height(self):
        chart = {"kind": "column", "categories": ["a"], "series": [{"name": "x", "values": [1]}]}
        self.assertIn("has no `height`", refused(self, PageTypeError, {"at": [0, 0], "chart": chart}))

    def test_a_layer_that_runs_out_of_the_part_under_it_says_how_far(self):
        said = refused(self, PageFullError, note([0.9, 0.2], width=0.3))
        self.assertIn("EMU past the right edge", said)
        self.assertNotIn("past the bottom", said)

    def test_two_layers_on_one_another_are_refused(self):
        said = refused(self, PageTypeError, note([0.1, 0.1]), note([0.2, 0.1]))
        self.assertIn("layer 2 lies over layer 1", said)

    def test_a_layer_holds_no_layers_however_deep(self):
        inside = {"panel": {"heading": "Box", "rows": [{"cells": [{"text": "in", "layers": []}]}]}}
        for layer in (note([0, 0], layers=[]), {"at": [0, 0], "height": 0.5, **inside}):
            with self.subTest(layer=layer):
                self.assertIn("holds no `layers` of its own", refused(self, PageTypeError, layer))

    def test_the_legend_is_not_laid_over_a_part(self):
        self.assertIn("the legend stands in a cell of its own",
                      refused(self, PageTypeError, {"at": [0, 0], "legend": True}))

    def test_a_key_of_a_row_is_refused_on_a_layer(self):
        self.assertIn("weight", refused(self, PageTypeError, note([0, 0], weight=2)))


class WhatALayerCarries(unittest.TestCase):
    def test_what_a_layer_draws_carries_its_place_through_layers_and_the_part_under_it_does_not(self):
        built = over_card(note([0.5, 0.5]))
        self.assertEqual(("rows.0.cells.0.layers.0", "rows.0.cells.0.layers.0", "rows.0.cells.0", "rows.0.cells.0"),
                         (over_box(built).where, named(built, "Over").where,
                          box_of(built, "Under").where, named(built, "Under").where))
        self.assertEqual(("card", "card"), (over_box(built).part, box_of(built, "Under").part))

    def test_an_arrow_ends_on_a_layer_that_has_an_id(self):
        built = compose({"card": UNDER, "layers": [note([0.6, 0.5], width=0.35, id="note")]},
                        {"cells": [{"card": {"heading": "Below"}, "id": "below"}, {"figure": "dot.png"}], "weight": 1},
                        links=[{"from": "below", "to": "note"}])
        (arrow,) = [element for element in built.build() if getattr(element, "arrow", False)]
        over = over_box(built).rect
        x, y = arrow.end
        self.assertTrue(over.left <= x <= over.right and over.top <= y <= over.bottom
                        and (x in (over.left, over.right) or y in (over.top, over.bottom)), (arrow.end, over))


class TheOverlapCheckOnAWrittenDeck(unittest.TestCase):
    """書き出した pptx で、重ねた組は上がらず、印を外した同じ頁は上がる (= 試験が空振りでない)。"""

    def findings(self, elements) -> list:
        deck = new_deck()
        add_page(deck, elements)
        with tempfile.TemporaryDirectory() as folder:
            path = save(deck, Path(folder) / "layers.pptx")
            return overlap.run(path)

    def test_words_laid_over_words_are_not_found_and_are_found_without_the_place(self):
        elements = over_card(note([0.1, 0.05], width=0.5)).build()
        self.assertEqual([], self.findings(elements))
        unplaced = [dataclasses.replace(element, where="") for element in elements]
        self.assertTrue(self.findings(unplaced))


if __name__ == "__main__":
    unittest.main()
