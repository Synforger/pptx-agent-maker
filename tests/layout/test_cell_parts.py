"""A part a compose cell holds is added by one class (= one file under cells/) and one line that registers it.

作り物の部品を試験の中で登録し、組み方 (= `core/rows.py`) を 1 行も直さずに、マスに置けて・測られて・自分の鍵を
ほかのマスで止められ・止める文に前置きが 1 度だけ付くことを見る。中に段を持つ部品は、`inner_rows` を箱ごとに返す
だけで、頁の凡例の数え方・濃い地の検査・部品の展開がその中を歩く。箱を 2 つ持つ部品も、箱ごとに歩かれる。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import MappingProxyType

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import named  # noqa: E402

from pptx_agent_maker.layout import types  # noqa: E402
from pptx_agent_maker.layout.geometry import Rect, cm  # noqa: E402
from pptx_agent_maker.layout.parts.page import Page, PageFullError  # noqa: E402
from pptx_agent_maker.layout.tokens import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.types.core import frame  # noqa: E402
from pptx_agent_maker.layout.types.core.part import PARTS, Part, PartTraits, Room, register  # noqa: E402
from pptx_agent_maker.layout.types.core.read import Spec  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402
from pptx_agent_maker.layout.types.core.rows import bare, stack  # noqa: E402
from pptx_agent_maker.project.files.recipes import expand_parts  # noqa: E402
from pptx_agent_maker.write import aspect  # noqa: E402

DATA = REPO / "tests" / "data"
#: 作り物の札の高さ (= 字の量によらない。測った高さで置かれたことを見るため)
STAMP_CM = 1.5


class Stamp(Part):
    """Made up for the test: words in a band of a fixed height, with a key of its own."""

    name = "stamp"
    keys = MappingProxyType({"stamp_note": "belongs to a stamp"})
    traits = PartTraits(keeps_height=True, stops_short=True, narrows=True)

    def read(self, spec: Spec, cell: dict, what: str) -> str:
        if not isinstance(cell["stamp"], str):
            raise PageTypeError(f"`stamp` is words, not {cell['stamp']!r}")
        return cell["stamp"]

    def measure(self, page: Page, spec: Spec, read: str, width: int, what: str) -> int | None:
        return cm(STAMP_CM)

    def draw(self, page: Page, spec: Spec, read: str, rect: Rect, what: str, room: Room) -> Rect | None:
        page.text(room.stood, read)
        return room.stood


class Tray(Part):
    """Made up for the test: a part that holds rows of cells, as a card that holds rows will."""

    name = "tray"

    def read(self, spec: Spec, cell: dict, what: str) -> list:
        return cell["tray"]["rows"]

    def draw(self, page: Page, spec: Spec, read: list, rect: Rect, what: str, room: Room) -> Rect | None:
        stack(page, spec, read, rect, f"{what}, tray", room.seen)
        return None

    def inner_rows(self, cell: dict) -> list[list]:
        tray = cell.get("tray")
        rows = tray.get("rows") if isinstance(tray, dict) else None
        return [rows] if isinstance(rows, list) and rows else []

    def with_inner_rows(self, cell: dict, rows: list[list]) -> dict:
        (inside,) = rows
        return {**cell, "tray": {**cell["tray"], "rows": inside}}


class Pair(Part):
    """Made up for the test: two boxes side by side, each on a ground of its own, each holding rows (= as a ring will)."""

    name = "pair"
    traits = PartTraits(grounds_inside=True)

    def read(self, spec: Spec, cell: dict, what: str) -> list:
        return cell["pair"]

    def draw(self, page: Page, spec: Spec, read: list, rect: Rect, what: str, room: Room) -> Rect | None:
        return None

    def inner_rows(self, cell: dict) -> list[list]:
        boxes = cell.get("pair")
        return [box["rows"] for box in boxes if isinstance(box, dict) and box.get("rows")] if isinstance(boxes, list) else []

    def with_inner_rows(self, cell: dict, rows: list[list]) -> dict:
        return {**cell, "pair": [{**box, "rows": inside} for box, inside in zip(cell["pair"], rows)]}


def compose(rows, **extra):
    return types.build({"type": "compose", "title": "A page", "rows": rows, **extra}, lambda name: DATA / name, aspect)


def row(*cells, **more):
    return {"cells": list(cells), **more}


#: 図の規則に掛からないよう、どの頁にも置く絵の段
PICTURE = row({"figure": "dot.png"}, weight=1)


class WithMadeUpParts(unittest.TestCase):
    """Registers the made-up parts for each test, and takes them out after it."""

    def setUp(self):
        for part in (Stamp(), Tray(), Pair()):
            register(part)
            self.addCleanup(PARTS.pop, part.name)


class AMadeUpPartStandsInACell(WithMadeUpParts):
    def test_it_is_placed_at_the_height_it_measures_where_valign_puts_it(self):
        built = compose([row({"card": {"heading": "Beside", "body": "words\n" * 6}},
                             {"stamp": "Stamped", "valign": "bottom"}), PICTURE])
        stamp, beside = named(built, "Stamped").rect, named(built, "Beside").rect
        self.assertEqual(cm(STAMP_CM), stamp.height)
        self.assertGreater(stamp.top, beside.top)

    def test_its_own_key_on_another_part_is_refused_in_the_words_every_part_uses(self):
        with self.assertRaises(PageTypeError) as raised:
            compose([row({"text": "words", "stamp_note": "x"}), PICTURE])
        self.assertIn("`stamp_note` belongs to a stamp, and this cell holds text", str(raised.exception))

    def test_a_cell_that_holds_nothing_names_it_after_the_parts_registered_before_it(self):
        with self.assertRaises(PageTypeError) as raised:
            compose([row({"weight": 1}), PICTURE])
        self.assertIn(", agenda, grid, stamp, tray, pair", str(raised.exception))

    def test_what_it_stops_with_says_the_cell_once(self):
        with self.assertRaises(PageTypeError) as raised:
            compose([row({"stamp": 3}), PICTURE])
        self.assertEqual("compose: row 1, cell 1: `stamp` is words, not 3", str(raised.exception))

    def test_a_row_lower_than_it_stops(self):
        page = Page("A page", DEFAULT)
        with self.assertRaises(PageFullError) as raised:
            stack(page, Spec({}, None, None, DEFAULT), [row({"stamp": "Stamped"}, weight=1)],
                  Rect(0, 0, cm(10), cm(STAMP_CM / 2)), "compose", [])
        self.assertIn("compose: row 1, cell 1: this stamp needs", str(raised.exception))


class APartThatHoldsRowsIsWalkedInto(WithMadeUpParts):
    def test_its_cells_are_laid_out_and_their_ids_take_arrows(self):
        built = compose([row({"tray": {"rows": [row({"card": {"heading": "In"}, "id": "in"})]}},
                             {"card": {"heading": "Out"}, "id": "out"}), PICTURE], links=[{"from": "in", "to": "out"}])
        (arrow,) = [element for element in built.build() if getattr(element, "arrow", False)]
        self.assertEqual((named(built, "In").rect.right < arrow.start[0], arrow.end[0] < named(built, "Out").rect.left),
                         (True, True))

    def test_the_legend_of_the_page_counts_a_legend_cell_inside_it(self):
        spec = Spec({"rows": [row({"tray": {"rows": [row({"legend": True})]}})]}, None, None, None)
        self.assertEqual(1, frame.legend_cells(spec))

    def test_the_deep_ground_check_looks_inside_it(self):
        rows = [row({"tray": {"rows": [row({"text": "on the ground"})]}})]
        self.assertEqual("text", bare(Spec({}, None, None, None), rows, "compose"))

    def test_a_recipe_part_inside_it_is_written_out(self):
        page = {"rows": [row({"tray": {"rows": [row({"part": "note", "fill": {"words": "hi"}})]}})]}
        expanded = expand_parts("p", page, {"note": {"text": "{words}"}})
        self.assertEqual({"text": "hi"}, expanded["rows"][0]["cells"][0]["tray"]["rows"][0]["cells"][0])


def pair(*boxes):
    """A cell holding the made-up pair, each box written as its rows."""
    return {"pair": [{"rows": rows} for rows in boxes]}


class APartWithTwoBoxesIsWalkedBoxByBox(WithMadeUpParts):
    def test_the_legend_of_the_page_counts_a_legend_cell_in_either_box(self):
        spec = Spec({"rows": [row(pair([row({"text": "a"})], [row({"legend": True})]))]}, None, None, None)
        self.assertEqual(1, frame.legend_cells(spec))

    def test_a_recipe_part_in_each_box_is_written_out_in_its_own_box(self):
        page = {"rows": [row(pair([row({"part": "note", "fill": {"words": "one"}})],
                                  [row({"part": "note", "fill": {"words": "two"}})]))]}
        expanded = expand_parts("p", page, {"note": {"text": "{words}"}})
        boxes = expanded["rows"][0]["cells"][0]["pair"]
        self.assertEqual([{"text": "one"}, {"text": "two"}], [box["rows"][0]["cells"][0] for box in boxes])

    def test_the_deep_ground_check_stops_at_the_part_before_its_boxes(self):
        # 箱の中はカードでも、箱そのものが自分の地を持たないので、部品の名前で止まる (= 中を見て通さない)
        rows = [row(pair([row({"card": {"heading": "in a box"}})]))]
        self.assertEqual("pair", bare(Spec({}, None, None, None), rows, "compose"))

    def test_the_deep_ground_check_does_not_look_inside_a_box_that_has_its_own_ground(self):
        # カードの中の文章は、カードの地の上に在る (= 外の地では見ない)
        rows = [row({"card": {"heading": "Card", "rows": [row({"text": "on the card"})]}})]
        self.assertEqual("", bare(Spec({}, None, None, None), rows, "compose"))


if __name__ == "__main__":
    unittest.main()
