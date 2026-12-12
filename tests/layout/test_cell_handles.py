"""The handles a part that stands outside the rows uses: read, measure and place one cell, find a drawn frame, tag what it draws.

表のセルの部品と重ねる部品は、段とマスの組み方 (= `core/rows.py`) の外で 1 マスの部品を扱う。そのための口が、
段の中と同じ止める文 (= 前置きが 1 度だけ) で読み・測り・置くこと、前に置いたマスの描いた枠を id で引けること、
描いた要素に印・部品の名前・位置を付けると書き出しが図形の名前に `pam:<印か部品の名前>:<位置>:<頁の中の番号>` と書き、
group の中の図形も同じ名前になることを見る。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from pptx.enum.shapes import MSO_SHAPE_TYPE

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from support.pages import build  # noqa: E402

from pptx_agent_maker.layout.geometry import Rect, cm  # noqa: E402
from pptx_agent_maker.layout.parts.elements import name_tag, shape_name  # noqa: E402
from pptx_agent_maker.layout.parts.page import Page, PageFullError  # noqa: E402
from pptx_agent_maker.layout.tokens import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.types import cells  # noqa: E402, F401 (= 読むと部品が登録される)
from pptx_agent_maker.layout.types.core.part import PARTS, LaidCell, Part, PartTraits, Room, register  # noqa: E402
from pptx_agent_maker.layout.types.core.read import Spec  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402
from pptx_agent_maker.layout.types.core.rows import (cell_fit, cell_height, cell_part, drawn_frame,  # noqa: E402
                                                     place_cell, stack, tagged)
from pptx_agent_maker.write import add_page, aspect, new_deck  # noqa: E402

#: 表のセルの部品が言う前置き (= 段の外の場所。組み方は、渡された前置きをそのまま付ける)
WHERE = "table 1, row 2, cell 3"


def page() -> Page:
    return Page("A page", DEFAULT)


def spec() -> Spec:
    return Spec({}, None, None, DEFAULT)


def row(*cells):
    return {"cells": list(cells)}


class Peek(Part):
    """Made up for the test: notes, when it is drawn, the frame of the cell named `peek` and the rect it was given."""

    name = "peek"
    traits = PartTraits()
    seen: list = []

    def read(self, spec: Spec, cell: dict, what: str) -> str:
        return cell["peek"]

    def fit(self, page: Page, spec: Spec, read: str, width: int, what: str) -> int | None:
        if read == "refuse":
            raise PageTypeError("this peek cannot tell its height")
        return None

    def draw(self, page: Page, spec: Spec, read: str, rect: Rect, what: str, room: Room) -> Rect | None:
        Peek.seen.append((drawn_frame(room.seen, read), rect))
        return None


class WithPeek(unittest.TestCase):
    def setUp(self):
        register(Peek())
        Peek.seen = []
        self.addCleanup(PARTS.pop, "peek")


class OneCellOutsideTheRows(unittest.TestCase):
    def test_it_is_read_as_the_part_it_names(self):
        self.assertEqual("card", cell_part({"card": {"heading": "Head"}}, WHERE).name)

    def test_a_cell_of_two_parts_is_refused_from_where_it_stands(self):
        with self.assertRaises(PageTypeError) as raised:
            cell_part({"card": {"heading": "Head"}, "text": "words"}, WHERE)
        self.assertTrue(str(raised.exception).startswith(f"{WHERE} holds card, text — one part per cell"))

    def test_it_is_measured_as_a_cell_of_a_row_is(self):
        held = page()
        laid: list[LaidCell] = []
        cell = {"card": {"heading": "Head", "body": "one\ntwo\nthree"}}
        stack(held, spec(), [row(cell)], Rect(0, 0, cm(8), cm(10)), "compose", laid)
        self.assertEqual(laid[0].drawn.height, cell_height(page(), spec(), cell, cm(8), WHERE))

    def test_a_part_that_takes_the_room_it_is_given_measures_none(self):
        self.assertIsNone(cell_height(page(), spec(), {"figure": "dot.png"}, cm(8), WHERE))

    def test_it_is_placed_in_the_rect_it_is_given_and_says_the_box_it_drew(self):
        held = page()
        cell = {"card": {"heading": "Head"}}
        rect = Rect(cm(2), cm(3), cm(6), cm(4))
        drawn = place_cell(held, spec(), cell, rect, cell_height(held, spec(), cell, rect.width, WHERE), True, WHERE, [])
        self.assertEqual(rect, drawn)
        self.assertTrue(held.elements)

    def test_a_rect_lower_than_a_part_of_its_own_height_stops_from_where_it_stands(self):
        held = page()
        cell = {"card": {"heading": "Head", "body": "one\ntwo\nthree\nfour"}}
        natural = cell_height(held, spec(), cell, cm(6), WHERE)
        with self.assertRaises(PageFullError) as raised:
            place_cell(held, spec(), cell, Rect(0, 0, cm(6), natural // 2), natural, True, WHERE, [])
        self.assertTrue(str(raised.exception).startswith(f"{WHERE}: this card needs {natural} EMU"))

    def test_what_a_part_stops_with_says_where_it_stands_once(self):
        with self.assertRaises(PageTypeError) as raised:
            place_cell(page(), spec(), {"text": "words", "valign": "sideways"}, Rect(0, 0, cm(6), cm(2)), None, True,
                       WHERE, [])
        self.assertEqual(1, str(raised.exception).count(WHERE))


class TheHeightACellsWidthTells(WithPeek):
    def test_a_picture_is_as_tall_as_its_width_makes_it(self):
        found = Spec({}, lambda name: REPO / "tests" / "data" / name, aspect, DEFAULT)
        self.assertEqual(cm(4) // 4, cell_fit(page(), found, {"figure": "wide.png"}, cm(4), WHERE))

    def test_a_part_whose_width_tells_no_height_says_none(self):
        self.assertIsNone(cell_fit(page(), spec(), {"peek": "x"}, cm(4), WHERE))

    def test_what_its_part_stops_with_says_where_it_stands_once(self):
        with self.assertRaises(PageTypeError) as raised:
            cell_fit(page(), spec(), {"peek": "refuse"}, cm(4), WHERE)
        self.assertEqual(f"{WHERE}: this peek cannot tell its height", str(raised.exception))


class ACellOfARowBelowBeforeItIsDrawn(WithPeek):
    def test_a_part_of_a_row_above_finds_the_cell_of_the_row_below(self):
        laid: list[LaidCell] = []
        stack(page(), spec(), [row({"peek": "below"}), row({"card": {"heading": "Below"}, "id": "below"})],
              Rect(0, 0, cm(20), cm(10)), "compose", laid)
        ((found, above),) = Peek.seen
        self.assertIsNotNone(found)
        self.assertGreater(found.top, above.bottom)


class TheFrameACellDrew(unittest.TestCase):
    def test_it_is_found_by_the_id_of_its_cell(self):
        laid: list[LaidCell] = []
        stack(page(), spec(), [row({"text": "beside"}, {"card": {"heading": "Head"}, "id": "head"})],
              Rect(0, 0, cm(20), cm(10)), "compose", laid)
        self.assertEqual(laid[1].drawn, drawn_frame(laid, "head"))
        self.assertGreater(drawn_frame(laid, "head").left, cm(9))

    def test_it_is_the_box_drawn_not_the_rest_of_the_cell(self):
        # 自分の高さで立つ表は、段より低く描かれる (= 引けるのは描いた枠で、マスの余りを含まない)
        laid: list[LaidCell] = []
        stack(page(), spec(), [row({"table": [["A", "B"], ["1", "2"]], "id": "numbers"},
                                   {"card": {"heading": "Tall", "body": "one\ntwo\nthree\nfour\nfive"}})],
              Rect(0, 0, cm(20), cm(10)), "compose", laid)
        self.assertLess(drawn_frame(laid, "numbers").height, laid[0].rect.height)

    def test_none_when_no_cell_has_that_id(self):
        laid: list[LaidCell] = []
        stack(page(), spec(), [row({"text": "words", "id": "words"})], Rect(0, 0, cm(20), cm(10)), "compose", laid)
        self.assertIsNone(drawn_frame(laid, "elsewhere"))

    def test_a_cell_inside_a_panel_is_found_too(self):
        laid: list[LaidCell] = []
        stack(page(), spec(), [row({"panel": {"heading": "Box", "rows": [row({"text": "in", "id": "inside"})]}})],
              Rect(0, 0, cm(20), cm(10)), "compose", laid)
        self.assertIsNotNone(drawn_frame(laid, "inside"))


class TaggedShapes(unittest.TestCase):
    def test_what_is_drawn_inside_the_block_carries_the_tag_and_nothing_else_does(self):
        held = page()
        held.text(Rect(0, 0, cm(4), cm(1)), "before")
        with tagged(held, "cell-part"):
            held.text(Rect(0, cm(2), cm(4), cm(1)), "inside")
        held.text(Rect(0, cm(4), cm(4), cm(1)), "after")
        tags = {element.text: element.tag for element in held.elements if getattr(element, "text", "") in ("before", "inside", "after")}
        self.assertEqual({"before": "", "inside": "cell-part", "after": ""}, tags)

    def test_a_tag_set_inside_another_block_is_kept(self):
        held = page()
        with tagged(held, "mark", where="rows.0.cells.0"):
            held.text(Rect(0, 0, cm(4), cm(1)), "outside")
            with tagged(held, "cell-part", part="table", where="rows.0.cells.0.table.1.1"):
                held.text(Rect(0, cm(2), cm(4), cm(1)), "in a cell")
        marks = {element.text: (element.tag, element.part, element.where) for element in held.elements
                 if getattr(element, "text", "") in ("outside", "in a cell")}
        self.assertEqual({"outside": ("mark", "", "rows.0.cells.0"),
                          "in a cell": ("cell-part", "table", "rows.0.cells.0.table.1.1")}, marks)

    def test_a_tag_that_could_not_be_read_back_from_a_name_is_refused(self):
        for written in ("Layer", "cell:part", "cell part"):
            with self.subTest(written=written), self.assertRaises(ValueError):
                with tagged(page(), written):
                    pass

    def test_every_shape_is_named_by_its_label_its_place_and_its_number_on_the_page(self):
        held = page()
        held.text(Rect(0, 0, cm(4), cm(1)), "plain")
        with tagged(held, part="card", where="rows.0.cells.1"):
            held.text(Rect(0, cm(2), cm(4), cm(1)), "in a cell")
        with tagged(held, "cell-part", part="table", where="rows.0.cells.2.table.1.1"):
            held.text(Rect(0, cm(4), cm(4), cm(1)), "in a table")
        slide = add_page(new_deck(), held.elements)
        names = {shape.text_frame.text: shape.name for shape in slide.shapes if shape.has_text_frame}
        number = {element.text: at for at, element in enumerate(held.elements, start=1) if hasattr(element, "text")}
        self.assertEqual({"plain": shape_name("text", "", number["plain"]),
                          "in a cell": shape_name("card", "rows.0.cells.1", number["in a cell"]),
                          "in a table": shape_name("cell-part", "rows.0.cells.2.table.1.1", number["in a table"])},
                         {words: names[words] for words in ("plain", "in a cell", "in a table")})
        self.assertEqual("pam:text::", names["plain"][:len("pam:text::")])
        # 頁の題・線・番号のように、マスの外の要素も名前を持つ (= 位置は空)
        self.assertTrue(all(name_tag(name) for name in names.values()), names)

    def test_the_shapes_inside_a_group_carry_the_name_of_their_element(self):
        chart = {"kind": "column", "categories": ["Q1", "Q2", "Q3"], "series": [{"name": "x", "values": [1, 3, 2]}],
                 "callouts": [{"at": "Q3", "text": "the new product"}]}
        built = build({"type": "compose", "title": "A page", "rows": [{"cells": [{"chart": chart}]}]})
        slide = add_page(new_deck(), built.build())
        groups = [shape for shape in slide.shapes if shape.shape_type == MSO_SHAPE_TYPE.GROUP]
        self.assertTrue(groups, "the chart with a callout is not written as a group")
        inside = [inner for group in groups for inner in group.shapes]
        self.assertTrue(inside)
        for shape in (*groups, *inside):
            with self.subTest(shape=shape.name):
                named = name_tag(shape.name)
                self.assertEqual(("chart", "rows.0.cells.0"), (named.label, named.where))

    def test_a_name_gives_back_its_label_its_place_and_its_number(self):
        self.assertEqual(("cell-part", "rows.0.cells.1.table.2.1", 12),
                         name_tag(shape_name("cell-part", "rows.0.cells.1.table.2.1", 12)))
        self.assertEqual(("text", "", 3), name_tag(shape_name("text", "", 3)))
        for other in ("TextBox 3", "Title", "pam:layer", "pam::x:4", "pam:layer:x", "pam:layer:a:b:4", "pptx:layer:p:4",
                      "pam:layer:p:x"):
            with self.subTest(other=other):
                self.assertIsNone(name_tag(other))

    def test_a_shape_is_laid_over_when_its_place_runs_through_layers(self):
        self.assertTrue(name_tag("pam:card:rows.0.cells.1.layers.0:5").laid_over)
        self.assertFalse(name_tag("pam:card:rows.0.cells.1:5").laid_over)
        self.assertFalse(name_tag("pam:card:rows.0.cells.1.panel.rows.0.cells.0:5").laid_over)
        self.assertFalse(name_tag("pam:card:rows.0.cells.1.relayers.0:5").laid_over)


if __name__ == "__main__":
    unittest.main()
