"""Boxes of a ring and a tree, and a bar of a timeline, that hold cells under their words; flows that shrink row by row.

見張るのは、輪と木の箱が字の下に段を持ち (= 中は幅から決まる高さで数え、輪の箱は一番高い箱に揃い、中のマスの `id`
に矢印が引け、濃い地の箱の中の字は止まり、中を歩く所が箱の中も歩く)、線表の棒が名前の下に絵の 1 行を持つこと
(= 名前は上で隣へ出ず、絵とアイコンだけを置け、またがる棒・字の部品・名・`id`・凡例を止める)、棒の名前を上に寄せる
口 (`Page.bar(words=)`) が書き出しまで届くこと、揃えた流れ図と下向きの流れ図が、足りない量を縮められる分の比で
行と段に配ること。
"""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import build, named  # noqa: E402

from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.parts.look import Style  # noqa: E402
from pptx_agent_maker.layout.geometry import Rect  # noqa: E402
from pptx_agent_maker.layout.parts.page import Page, PageFullError  # noqa: E402
from pptx_agent_maker.layout.tokens import theme_from  # noqa: E402
from pptx_agent_maker.layout.types.cells.ring import Ring  # noqa: E402
from pptx_agent_maker.layout.types.cells.tree import Tree  # noqa: E402
from pptx_agent_maker.layout.types.core import frame  # noqa: E402
from pptx_agent_maker.layout.types.core.read import Spec  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402
from pptx_agent_maker.project.files.recipes import expand_parts  # noqa: E402
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402

S = DEFAULT.spacing
DEEP = theme_from({"grounds": {"Deep": "8B1E3F"}})
#: 箱が頁の高さを使う資料 (= 余った高さを、伸びる箱の段へ配る)
PAGE_TALL = theme_from({"box_height": "page"})
CHART = {"kind": "column", "y": "Count", "categories": ["A", "B"], "series": [{"name": "Count", "values": [3, 5]}]}
#: 縦横 16 x 4 の絵 (= `tests/data/wide.png`)。`dot.png` は 8 x 8
WIDE, DOT = "wide.png", "dot.png"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun"]


def row(*cells, **more):
    return {"cells": list(cells), **more}


def compose(rows, theme=DEFAULT, **extra):
    return build({"type": "compose", "title": "A page", "rows": rows, **extra}, theme)


def of(page, kind):
    return [element for element in page.build() if element.kind == kind]


def box_round(page, words):
    """The box drawn round the words given (= the smallest one that holds them)."""
    inside = named(page, words).rect
    return min((box.rect for box in of(page, "box") if box.rect.contains(inside)), key=lambda rect: rect.height)


def ring_of(first, *rest):
    return [first, *(rest or (["Do", "the work"], ["Check", "what came"], ["Act", "on it"]))]


def timeline(*bars, theme=DEFAULT, **extra):
    return build({"type": "timeline", "title": "A plan", "periods": MONTHS,
                  "lanes": [{"name": "Work", "bars": list(bars)}], **extra}, theme)


def bar(start, end, text="step", **more):
    return {"from": start, "to": end, "text": text, **more}


def icons(*names):
    return [row(*({"figure": name} for name in names))]


def refused(test, build_it, *said):
    with test.assertRaises(PageTypeError) as raised:
        build_it()
    for words in said:
        test.assertIn(words, str(raised.exception))


def baked(page) -> str:
    """The slide XML a built page is written as."""
    with tempfile.TemporaryDirectory() as tmp:
        deck = new_deck(page.theme)
        add_page(deck, page.build(), page.theme)
        path = save(deck, Path(tmp) / "page.pptx")
        with zipfile.ZipFile(path) as archive:
            return archive.read("ppt/slides/slide1.xml").decode("utf-8")


def shape_of(xml: str, text: str) -> str:
    """The shape whose words contain this text."""
    return next(shape for shape in re.findall(r"<p:sp>.*?</p:sp>", xml, re.S) if text in shape)


class ABoxOfARingHoldsRows(unittest.TestCase):
    def test_every_box_stands_as_tall_as_the_one_that_holds_a_picture_under_its_words(self):
        page = compose([row({"ring": ring_of({"heading": "Plan", "body": "the week", "rows": [row({"figure": WIDE})]})})])
        heights = {box.rect.height for box in of(page, "box")}
        self.assertEqual(1, len(heights))
        plan, picture = box_round(page, "Plan"), of(page, "figure")[0].rect
        self.assertTrue(plan.contains(picture))
        self.assertLess(named(page, "the week").rect.bottom, picture.top)
        words_only = compose([row({"ring": ring_of(["Plan", "the week"])})], no_figure="a ring of words alone")
        self.assertGreater(heights.pop(), box_round(words_only, "Plan").height)

    def test_an_arrow_reaches_a_cell_inside_a_box_by_its_id(self):
        first = {"heading": "Plan", "rows": [row({"figure": WIDE, "id": "pic"})]}
        page = compose([row({"ring": ring_of(first)}, {"card": {"heading": "Note", "body": "see"}, "id": "note"})],
                       links=[{"from": "note", "to": "pic"}])
        picture = of(page, "figure")[0].rect
        ends = [line for line in of(page, "line") if line.rect.left == picture.right or line.rect.right == picture.right]
        self.assertTrue(ends, "the arrow from the note ends on the picture's edge")

    def test_a_chart_in_a_box_is_refused_by_name(self):
        first = {"heading": "Count", "rows": [row({"chart": CHART})]}
        refused(self, lambda: compose([row({"ring": ring_of(first)})]),
                "the height of this chart cannot be told from its width", "`card`", "`panel`")

    def test_words_straight_on_a_deep_box_are_refused(self):
        first = {"heading": "Plan", "tone": "Deep", "rows": [row({"text": "words on a deep ground"})]}
        refused(self, lambda: compose([row({"ring": ring_of(first)}), row({"figure": DOT}, weight=1)], DEEP),
                "stands straight on the ground of this box")

    def test_a_ring_whose_boxes_hold_pictures_is_still_refused_straight_on_a_deep_panel(self):
        # 箱が段を持っても、輪は自分の箱と矢印を描く部品 (= 中の絵が自分の地を持っても、輪そのものは読めない)
        first = {"heading": "Plan", "rows": [row({"figure": WIDE})]}
        panel = {"panel": {"tone": "Deep", "rows": [row({"ring": ring_of(first)})]}}
        refused(self, lambda: compose([row(panel)], DEEP), "a ring stands straight on the ground of this panel")

    def test_the_walks_go_into_its_boxes_box_by_box(self):
        ring = ring_of({"heading": "A", "rows": [row({"legend": True})]}, ["B", ""],
                       {"heading": "C", "rows": [row({"part": "note", "fill": {"words": "hi"}})]})
        cell = {"ring": ring}
        self.assertEqual(2, len(Ring().inner_rows(cell)))
        self.assertEqual(1, frame.legend_cells(Spec({"rows": [row(cell)]}, None, None, None)))
        expanded = expand_parts("p", {"rows": [row(cell)]}, {"note": {"text": "{words}"}})
        boxes = expanded["rows"][0]["cells"][0]["ring"]
        self.assertEqual({"text": "hi"}, boxes[2]["rows"][0]["cells"][0])
        self.assertEqual(["B", ""], boxes[1])


class ABoxOfATreeHoldsRows(unittest.TestCase):
    TREE = {"heading": "Sales", "rows": [row({"text": "Everything that reaches a buyer"})], "children": [
        {"heading": "New", "body": "buyers to come"},
        {"heading": "Kept", "rows": [row({"table": [["Measure", "Goal"], ["Renewals", "90%"]]})]}]}

    def test_its_words_stand_at_the_top_and_a_table_under_them_and_a_level_is_its_tallest_box(self):
        page = compose([row({"tree": self.TREE}), row({"figure": DOT}, weight=1)])
        kept, table = box_round(page, "Kept"), of(page, "table")[0].rect
        self.assertTrue(kept.contains(table))
        self.assertLess(named(page, "Kept").rect.bottom, table.top)
        self.assertEqual(kept.height, box_round(page, "New").height)
        self.assertTrue(box_round(page, "Sales").contains(named(page, "Everything that reaches a buyer").rect))

    def test_its_inner_rows_go_root_first_and_come_back_in_the_same_order(self):
        def box(heading, words, *children):
            return {"heading": heading, "rows": [row({"text": words})], "children": list(children)}

        cell = {"tree": box("Root", "r", box("Left", "l", box("Leaf", "f")), {"heading": "Bare"}, box("Right", "g"))}
        self.assertEqual(["r", "l", "f", "g"], [rows[0]["cells"][0]["text"] for rows in Tree().inner_rows(cell)])
        swapped = Tree().with_inner_rows(cell, [[row({"text": word})] for word in ("1", "2", "3", "4")])
        self.assertEqual(["1", "2", "3", "4"], [rows[0]["cells"][0]["text"] for rows in Tree().inner_rows(swapped)])
        self.assertEqual("Right", swapped["tree"]["children"][2]["heading"])
        self.assertNotIn("rows", swapped["tree"]["children"][1])

    def test_a_chart_in_a_box_is_refused_by_name(self):
        tree = {"heading": "Root", "children": [{"heading": "Count", "rows": [row({"chart": CHART})]}]}
        refused(self, lambda: compose([row({"tree": tree}), row({"figure": DOT}, weight=1)]),
                "the height of this chart cannot be told from its width", "a box of a ring or a tree")

    def test_a_card_in_a_box_gives_the_tree_no_share_of_the_page_in_a_deck_that_uses_its_height(self):
        # 木は自分の高さで立つので、中のカードを理由に段の余りを受けると、木の下が空く
        tree = {"heading": "Root", "children": [
            {"heading": "Left", "rows": [row({"card": {"heading": "Inside", "body": "a card"}})]}, {"heading": "Right"}]}
        page = compose([row({"tree": tree}), row({"card": {"heading": "Below", "body": "the rest"}})], PAGE_TALL,
                       no_figure="a tree and a card")
        self.assertEqual(PAGE_TALL.spacing.gap_y, box_round(page, "Below").top - box_round(page, "Left").bottom)


class ABarOfATimelineHoldsARowOfPictures(unittest.TestCase):
    def test_its_name_stands_on_top_and_the_pictures_under_it_inside_the_bar(self):
        page = timeline(bar(0, 3, "review", rows=icons(DOT, DOT)), bar(3, 6, "ship"))
        review = next(element for element in of(page, "bar") if element.text == "review")
        pictures = [element.rect for element in of(page, "figure")]
        self.assertEqual(2, len(pictures))
        for picture in pictures:
            self.assertTrue(review.rect.contains(picture))
            self.assertGreaterEqual(picture.top, review.rect.top + S.bar_pad_y + review.words + S.gap_s)
        self.assertIsNotNone(review.words)
        self.assertIsNone(next(element for element in of(page, "bar") if element.text == "ship").words)

    def test_only_its_row_grows_and_a_bar_without_rows_stands_as_before(self):
        plain = timeline(bar(0, 3, "review"), bar(3, 6, "ship"))
        held = timeline(bar(0, 3, "review", rows=icons(DOT, DOT)), bar(3, 6, "ship"))
        tall = {element.text: element.rect.height for element in of(held, "bar")}
        self.assertGreater(tall["review"], {e.text: e.rect.height for e in of(plain, "bar")}["review"])

    def test_a_long_name_stays_in_the_bar_over_its_pictures(self):
        name = "a name far too long to sit on one line of so short a bar"
        page = timeline(bar(0, 1, name, rows=icons(DOT)))
        self.assertFalse([element for element in of(page, "label") if element.text == name])

    def test_what_a_bar_cannot_hold_is_refused(self):
        cases = [
            (bar(0, 2, "x", rows=icons(DOT), spans=2), "spans lanes and holds `rows`"),
            (bar(0, 2, "x", rows=icons(DOT) * 2), "`rows` of a bar is one row of cells"),
            (bar(0, 2, "x", rows=[row({"text": "words"})]), "holds text, and a bar holds pictures and icons"),
            (bar(0, 2, "x", rows=[row({"figure": DOT, "caption": "c"})]), "takes no `caption`"),
            (bar(0, 2, "x", rows=[row({"figure": DOT, "id": "p"})]), "takes no `id`"),
            (bar(0, 2, "x", rows=[row({"legend": True})]),
             "the legend stands under the page, or in a cell of a compose page"),
        ]
        for written, said in cases:
            with self.subTest(said=said):
                lanes = [{"name": "Work", "bars": [written]}, {"name": "More", "bars": [bar(3, 4)]}]
                refused(self, lambda: build({"type": "timeline", "title": "t", "periods": MONTHS, "lanes": lanes}),
                        said)


class TheWordsOfABarStandOnTop(unittest.TestCase):
    def test_words_set_the_name_in_a_band_under_the_top_padding_and_the_icon_in_its_middle(self):
        page = Page("A page", DEFAULT)
        rect = Rect(0, 0, 3_000_000, 1_500_000)
        line = DEFAULT.line_height(DEFAULT.type.body)
        page.bar(rect, "Name", Style(tone="box", icon=(REPO / "tests" / "data" / DOT, 1.0)), words=line)
        drawn, icon = page.elements[-2], page.elements[-1]
        self.assertEqual(line, drawn.words)
        self.assertEqual(rect.top + S.bar_pad_y, icon.rect.top)

    def test_the_written_bar_is_anchored_at_the_top_only_when_it_holds_rows(self):
        xml = baked(timeline(bar(0, 3, "review", rows=icons(DOT, DOT, DOT)), bar(3, 6, "ship")))
        self.assertIn('anchor="t"', shape_of(xml, "review"))
        self.assertIn(f'tIns="{S.bar_pad_y}"', shape_of(xml, "review"))
        self.assertIn('anchor="ctr"', shape_of(xml, "ship"))


class AFlowShrinksItsPicturesRowByRow(unittest.TestCase):
    def test_a_flow_whose_rows_line_up_shares_what_is_missing_by_what_each_row_can_give(self):
        seen = {"heading": "Seen", "rows": [row({"figure": WIDE})]}
        under = {"heading": "Under", "rows": [row({"figure": DOT})]}
        wordy = ["Wordy", " ".join(["word"] * 48)]

        def flow(first, second, **extra):
            return build({"type": "flow", "title": "A page", "align_rows": True, "stages": [
                {"name": "One", "nodes": [first, second]}, {"name": "Two", "nodes": [wordy, ["Then", "more"]]}],
                **extra})

        page = flow(seen, under)
        self.assertLessEqual(box_round(page, "Under").bottom, page.body.bottom)
        self.assertEqual(box_round(page, "Seen").height, box_round(page, "Wordy").height)
        self.assertEqual(box_round(page, "Under").height, box_round(page, "Then").height)
        # 行の下限は、その行で一番縮められないノード (= 字の多いノード) が決める。絵は縮んでも、字は切れない
        words_only = flow(["Seen", ""], ["Under", ""], no_figure="words alone")
        self.assertGreaterEqual(box_round(page, "Wordy").height, box_round(words_only, "Wordy").height)

    def test_a_flow_that_runs_down_brings_its_pictures_down_to_the_body(self):
        node = {"heading": "Seen", "rows": [row({"figure": DOT})]}
        page = build({"type": "flow", "title": "A page", "direction": "down", "stages": [
            {"name": "One", "nodes": [node]}, {"name": "Two", "nodes": [["Next", "step"]]}]})
        self.assertLessEqual(box_round(page, "Next").bottom, page.body.bottom)
        picture = of(page, "figure")[0].rect
        self.assertLess(picture.height, page.body.width)

    def test_a_flow_whose_words_alone_do_not_fit_is_still_refused(self):
        nodes = [["Step", "words " * 40] for _ in range(4)]
        with self.assertRaises(PageFullError):
            build({"type": "flow", "title": "A page", "align_rows": True, "stages": [
                {"name": "One", "nodes": nodes + [{"heading": "Seen", "rows": [row({"figure": DOT})]}]},
                {"name": "Two", "nodes": nodes}]})


if __name__ == "__main__":
    unittest.main()
