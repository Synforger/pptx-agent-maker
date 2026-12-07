"""Boxes that hold rows of cells under their words: a card of a compose cell and a node of a flow.

見張るのは、字は上・段はその下の箱の内側に組まれること、高さが字と中の段の合計になること (= 中に残りを取る段が
在ればカードは残りを取り、ノードは中の絵を幅から決まる高さで数えて、段に入りきらなければ絵だけ縮める)、ほかの箱は
`rows` を止めたままなこと、濃い地の箱の中の字を止めること、中のグラフと絵が頁の図解に数えられること、中を歩く所
(= 凡例・部品の展開) がカードの中も歩くこと。
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from pptx import Presentation

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import build, named  # noqa: E402

from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.parts.elements import TEXT_INSET_Y  # noqa: E402
from pptx_agent_maker.layout.tokens import theme_from  # noqa: E402
from pptx_agent_maker.layout.types.core import frame  # noqa: E402
from pptx_agent_maker.layout.types.core.read import Spec  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402
from pptx_agent_maker.project.files.recipes import expand_parts  # noqa: E402
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402

S = DEFAULT.spacing
GROUNDS = {"Deep": "8B1E3F", "Pale": "EAF0F8"}
FILLED = theme_from({"grounds": GROUNDS})
OUTLINED = theme_from({"grounds": GROUNDS, "card_look": "outlined"})
CHART = {"kind": "column", "y": "Count", "categories": ["A", "B"], "series": [{"name": "Count", "values": [3, 5]}]}
#: 縦横 16 x 4 の絵 (= `tests/data/wide.png`)
WIDE = "wide.png"


def row(*cells, **more):
    return {"cells": list(cells), **more}


def card(heading="A card", body="Some words", **keys):
    return {"card": {"heading": heading, "body": body, **keys}}


def compose(rows, theme=DEFAULT, **extra):
    return build({"type": "compose", "title": "A page", "rows": rows, **extra}, theme)


def flow(*stages, **extra):
    return build({"type": "flow", "title": "A page", "stages": list(stages), **extra})


def stage(name, *nodes, **extra):
    return {"name": name, "nodes": list(nodes), **extra}


def boxes(page):
    return [element for element in page.build() if element.kind == "box"]


def box_round(page, words):
    """The box drawn round the words given (= the smallest one that holds them)."""
    inside = named(page, words).rect
    return min((box.rect for box in boxes(page) if box.rect.contains(inside)), key=lambda rect: rect.height)


#: 図の規則に掛からないよう、字だけの頁に置く絵の段
PICTURE = row({"figure": "dot.png"}, weight=1)


class ACardHoldsRowsUnderItsWords(unittest.TestCase):
    def test_its_words_stand_at_the_top_and_its_rows_under_them_inside_its_padding(self):
        page = compose([row(card("Holder", "its words", rows=[row({"text": "Inside"})])), PICTURE])
        outer, inside = box_round(page, "Holder"), named(page, "Inside").rect
        words = named(page, "its words").rect
        self.assertEqual(outer.top + S.pad, named(page, "Holder").rect.top)
        self.assertGreater(inside.top, words.top)
        self.assertEqual((outer.left + S.pad, outer.right - S.pad), (inside.left, inside.right))
        self.assertLessEqual(inside.bottom, outer.bottom - S.pad)

    def test_its_height_is_its_words_a_gap_and_its_rows(self):
        plain = compose([row(card("Holder", "its words")), PICTURE])
        held = compose([row(card("Holder", "its words", rows=[row({"text": "Inside"})])), PICTURE])
        inside = named(held, "Inside").rect.height
        self.assertEqual(box_round(plain, "Holder").height + S.gap_s + inside, box_round(held, "Holder").height)

    def test_a_chart_inside_takes_the_rest_of_the_page_and_is_the_figure_of_the_page(self):
        page = compose([row(card("Holder", "its words", rows=[row({"chart": CHART})]))])
        self.assertEqual(page.body.bottom, box_round(page, "Holder").bottom)

    def test_its_words_stand_at_the_top_in_the_outlined_look_too(self):
        page = compose([row(card("Holder", "", rows=[row({"text": "Inside"})])), PICTURE], OUTLINED)
        self.assertEqual(box_round(page, "Holder").top + S.pad, named(page, "Holder").rect.top)
        self.assertFalse(named(page, "Holder").middle)

    def test_the_frame_of_its_words_ends_above_its_rows_in_the_written_deck(self):
        page = compose([row(card("Holder", "its words", rows=[row({"chart": CHART})]))])
        with tempfile.TemporaryDirectory() as tmp:
            deck = new_deck(DEFAULT)
            add_page(deck, page.build(), DEFAULT)
            slide = Presentation(save(deck, Path(tmp) / "boxes.pptx")).slides[0]
            words = next(shape for shape in slide.shapes if shape.has_text_frame and shape.text_frame.text == "its words")
            chart = next(shape for shape in slide.shapes if shape.has_chart)
        self.assertLessEqual(words.top + words.height, chart.top)

    def test_the_cards_beside_it_set_their_words_from_the_top_in_the_outlined_look(self):
        page = compose([row(card("Holder", "", rows=[row({"text": "Inside"})]), card("Beside", "words")), PICTURE],
                       OUTLINED)
        beside = named(page, "Beside")
        self.assertFalse(beside.middle)
        self.assertEqual(box_round(page, "Beside").top + S.pad, beside.rect.top)

    def test_a_card_inside_a_card_and_cells_beside_each_other(self):
        page = compose([row(card("Holder", "", rows=[row(card("Left", ""), card("Right", ""))])), PICTURE])
        left, right = box_round(page, "Left"), box_round(page, "Right")
        self.assertEqual(right.left - left.right, S.gap_x)


class WhatABoxHoldingRowsRefuses(unittest.TestCase):
    def refused(self, page, *said):
        with self.assertRaises(PageTypeError) as raised:
            page()
        for words in said:
            self.assertIn(words, str(raised.exception))

    def test_a_tag_holds_no_rows(self):
        self.refused(lambda: compose([row({"card": {"heading": "T", "tag": True, "rows": [row({"text": "x"})]}}),
                                      PICTURE]), "a tag is one line of its heading — it holds no `rows`")

    def test_empty_rows(self):
        self.refused(lambda: compose([row(card(rows=[])), PICTURE]), "card: `rows` is the rows of cells")

    def test_an_unknown_key_in_a_card_points_to_its_rows(self):
        self.refused(lambda: compose([row({"card": {"heading": "A", "chart": CHART}})]), "does not take chart", "`rows`")

    def test_words_straight_on_a_deep_card_in_the_filled_look(self):
        self.refused(lambda: compose([row(card(tone="Deep", rows=[row({"text": "on the ground"})])), PICTURE], FILLED),
                     "compose: row 1, cell 1, card: a text stands straight on the ground of this box")

    def test_a_card_on_a_deep_card_and_words_on_a_deep_card_in_the_outlined_look_are_let_through(self):
        compose([row(card(tone="Deep", rows=[row(card("On it", ""))])), PICTURE], FILLED)
        compose([row(card(tone="Deep", rows=[row({"text": "on the ground"})])), PICTURE], OUTLINED)


class TheOtherBoxesHoldWordsOnly(unittest.TestCase):
    """The boxes that share the reading of a card and do not hold rows stop them, saying where they can go."""

    def refused(self, spec):
        with self.assertRaises(PageTypeError) as raised:
            build(spec)
        self.assertIn("does not take rows", str(raised.exception))
        self.assertIn("`panel`", str(raised.exception))

    def test_a_card_of_the_cards_type(self):
        self.refused({"type": "cards", "title": "t", "figure": "dot.png",
                      "cards": [{"heading": "A", "rows": [row({"text": "x"})]}]})

    def test_a_node_of_a_roadmap(self):
        node = {"heading": "A", "rows": [row({"text": "x"})]}
        self.refused({"type": "compose", "title": "t", "rows": [row({"roadmap": {"stages": [
            {"name": "S", "nodes": [node]}, {"name": "T"}]}}), PICTURE]})

    def test_a_box_of_a_ring(self):
        boxes_of_ring = [{"heading": "A", "rows": [row({"text": "x"})]}, ["B", ""], ["C", ""]]
        self.refused({"type": "compose", "title": "t", "rows": [row({"ring": boxes_of_ring})]})


class ANodeOfAFlowHoldsRows(unittest.TestCase):
    def test_a_picture_in_a_node_is_as_tall_as_its_width_makes_it_and_is_the_figure_of_the_page(self):
        node = {"heading": "Seen", "rows": [row({"figure": WIDE})]}
        page = flow(stage("One", node), stage("Two", ["Next", "step"]))
        picture = next(element for element in page.build() if element.kind == "figure")
        self.assertAlmostEqual(picture.rect.width / 4, picture.rect.height, delta=2)
        outer = box_round(page, "Seen")
        self.assertEqual(outer.bottom - S.pad, picture.rect.bottom)

    def test_a_picture_too_tall_for_the_stage_is_brought_down_to_what_is_left(self):
        tall = {"heading": "Seen", "rows": [row({"figure": "dot.png"})]}
        page = flow(stage("One", tall, ["Below", "it"]), stage("Two", ["Next", "step"]))
        self.assertLessEqual(box_round(page, "Below").bottom, page.body.bottom)

    def test_the_nodes_of_a_flow_that_runs_down_hold_rows_side_by_side(self):
        node = {"heading": "Seen", "rows": [row({"figure": WIDE})]}
        page = flow(stage("One", node, ["Beside", "it"]), stage("Two", ["Next", "step"]), direction="down")
        self.assertEqual(box_round(page, "Seen").top, box_round(page, "Beside").top)

    def test_a_chart_in_a_node_is_refused_by_name(self):
        node = {"heading": "Count", "rows": [row({"chart": CHART})]}
        with self.assertRaises(PageTypeError) as raised:
            flow(stage("One", node), stage("Two", ["Next", "step"]))
        self.assertIn("the height of this chart cannot be told from its width", str(raised.exception))

    def test_a_legend_cell_in_a_node_is_refused(self):
        node = {"heading": "Seen", "rows": [row({"legend": True})]}
        with self.assertRaises(PageTypeError) as raised:
            flow(stage("One", node), stage("Two", ["Next", {"heading": "step", "rows": [row({"figure": WIDE})]}]))
        self.assertIn("the legend stands under the page, or in a cell of a compose page", str(raised.exception))

    def test_an_id_in_a_node_is_refused(self):
        node = {"heading": "Seen", "rows": [row({"figure": WIDE, "id": "pic"})]}
        with self.assertRaises(PageTypeError) as raised:
            flow(stage("One", node), stage("Two", ["Next", "step"]))
        self.assertIn("`id = 'pic'`", str(raised.exception))


class TheWalksGoIntoACard(unittest.TestCase):
    def test_a_legend_cell_inside_a_card_is_counted(self):
        spec = Spec({"rows": [row(card(rows=[row({"legend": True})]))]}, None, None, None)
        self.assertEqual(1, frame.legend_cells(spec))

    def test_a_recipe_part_inside_a_card_is_written_out(self):
        page = {"rows": [row(card(rows=[row({"part": "note", "fill": {"words": "hi"}})]))]}
        expanded = expand_parts("p", page, {"note": {"text": "{words}"}})
        self.assertEqual({"text": "hi"}, expanded["rows"][0]["cells"][0]["card"]["rows"][0]["cells"][0])


if __name__ == "__main__":
    unittest.main()
