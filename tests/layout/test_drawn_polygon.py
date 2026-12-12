"""A shape of straight edges (= `Polygon`) is drawn on a page and written as one freeform, and a chart kind can be drawn with it.

見張るのは 4 つ ― 頁が `polygon` で点の並びを受けて枠を計算し、描けない点の並びを止めること、書き出した pptx に点が
そのまま 1 つの図形で残ること (= 枠・塗り・枠線・名前)、図形で描く種類の登録 (`DRAWN_KINDS`) の先へ `place_chart` が
グラフを渡して図解に数えること、揃える表の列には渡さず止めること。
"""

from __future__ import annotations

import importlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from pptx import Presentation  # noqa: E402
from pptx.enum.dml import MSO_FILL  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE_TYPE  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402

from pptx_agent_maker import DEFAULT, PageTypeError  # noqa: E402
from pptx_agent_maker.layout.geometry import Rect  # noqa: E402
from pptx_agent_maker.layout.parts.elements import Chart, Polygon, shape_name  # noqa: E402
from pptx_agent_maker.layout.types.bodies.chart import bars  # noqa: E402
from pptx_agent_maker.layout.types.bodies.chart.drawn import DRAWN_KINDS  # noqa: E402
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402
from support.pages import build  # noqa: E402

#: 枠が要る要素の枠 (= 書き出しは点だけを読むので、点の枠と同じにしておく)
BOX = Rect(100, 200, 600, 400)
#: 辺が斜めの四角 (= 枠は左 100・上 200・幅 600・高さ 400)
SLANTED = ((100, 300), (400, 200), (700, 450), (300, 600))
PLACED: list = []


def draw_a_triangle(page, spec, written, rect, what, look) -> None:
    """The placer of a kind drawn with shapes, as a test stands one in: a triangle over the left half of the room it was given."""
    PLACED.append((written, rect, what, look))
    page.polygon(((rect.left, rect.bottom), (rect.left + rect.width // 2, rect.bottom),
                  (rect.left, rect.top)), look["colour"])


def written_shape(element: Polygon):
    """The one shape python-pptx reads back when the polygon is written out and the deck is opened again."""
    with tempfile.TemporaryDirectory() as tmp:
        deck = new_deck()
        add_page(deck, [element])
        saved = save(deck, Path(tmp) / "polygon.pptx")
        [shape] = Presentation(str(saved)).slides[0].shapes
        return shape


class APolygonIsWrittenAsOneFreeform(unittest.TestCase):

    def test_its_box_is_the_box_round_its_points(self) -> None:
        shape = written_shape(Polygon("polygon", BOX, SLANTED, "FF0000"))
        self.assertEqual(MSO_SHAPE_TYPE.FREEFORM, shape.shape_type)
        self.assertEqual((100, 200, 600, 400), (shape.left, shape.top, shape.width, shape.height))

    def test_the_points_stand_where_they_were_given(self) -> None:
        path = written_shape(Polygon("polygon", BOX, SLANTED, "FF0000"))._element.find(".//" + qn("a:path"))
        points = [(int(p.get("x")), int(p.get("y"))) for p in path.iter(qn("a:pt"))]
        self.assertEqual([(x - 100, y - 200) for x, y in SLANTED], points[:len(SLANTED)])
        self.assertIsNotNone(path.find(qn("a:close")), "an open path would not fill")

    def test_it_is_filled_and_has_no_edge_unless_one_is_asked_for(self) -> None:
        plain = written_shape(Polygon("polygon", BOX, SLANTED, "FF0000"))
        self.assertEqual("FF0000", str(plain.fill.fore_color.rgb))
        self.assertEqual(MSO_FILL.BACKGROUND, plain.line.fill.type)
        edged = written_shape(Polygon("polygon", BOX, SLANTED, "FF0000", "00FF00"))
        self.assertEqual("00FF00", str(edged.line.color.rgb))

    def test_the_themes_shape_style_is_not_carried_along(self) -> None:
        shape = written_shape(Polygon("polygon", BOX, SLANTED, "FF0000"))
        self.assertIsNone(shape._element.find(qn("p:style")), "LibreOffice draws a shadow the style refers to")

    def test_a_tagged_polygon_takes_the_name_of_its_tag_and_its_place(self) -> None:
        shape = written_shape(Polygon("polygon", BOX, SLANTED, "FF0000", tag="cell-part", where="rows.0.cells.1"))
        self.assertEqual(shape_name("cell-part", "rows.0.cells.1", 1), shape.name)


class APageTakesAPolygon(unittest.TestCase):

    def drawn(self, points):
        """What `Page.polygon` laid down, from a page of the triangle placer."""
        written = []

        def place(page, spec, chart, rect, what, look) -> None:
            page.polygon(points, "123456", outline="654321")
            written.extend(e for e in page.elements if isinstance(e, Polygon))

        with mock.patch.dict(DRAWN_KINDS, {"stub": place}):
            build({"type": "chart", "title": "A drawn chart", "chart": {"kind": "stub"}})
        return written

    def test_the_page_works_out_the_box_and_keeps_the_points_in_order(self) -> None:
        [polygon] = self.drawn(SLANTED)
        self.assertEqual((100, 200, 600, 400), (polygon.rect.left, polygon.rect.top, polygon.rect.width, polygon.rect.height))
        self.assertEqual(SLANTED, polygon.points)
        self.assertEqual(("123456", "654321"), (polygon.colour, polygon.outline))

    def test_fewer_than_three_points_or_all_on_one_line_are_refused(self) -> None:
        for points in (SLANTED[:2], ((0, 0), (5, 5), (9, 0), (9, 0))[:2], ((0, 7), (50, 7), (90, 7)),
                       ((7, 0), (7, 50), (7, 90))):
            with self.subTest(points=points), self.assertRaises(ValueError):
                self.drawn(points)


class AChartOfADrawnKindIsHandedOnAndCounted(unittest.TestCase):

    def test_a_registered_kind_is_one_a_chart_can_be(self) -> None:
        """`KINDS` is read once at import, so the kinds of a registry that is filled are seen by reading `bars` again."""
        try:
            with mock.patch.dict(DRAWN_KINDS, {"stub": draw_a_triangle}):
                seen = importlib.reload(bars).KINDS
        finally:
            importlib.reload(bars)
        self.assertIn("stub", seen)
        self.assertNotIn("stub", bars.KINDS)

    def test_the_chart_goes_to_the_placer_of_its_kind_with_the_room_and_the_look(self) -> None:
        PLACED.clear()
        with mock.patch.dict(DRAWN_KINDS, {"stub": draw_a_triangle}):
            built = build({"type": "chart", "title": "A drawn chart", "chart": {"kind": "stub", "note": 1}})
        [(written, rect, what, look)] = PLACED
        self.assertEqual({"kind": "stub", "note": 1}, written)
        self.assertEqual({"size", "colour", "line"}, set(look))
        self.assertEqual(look["size"], DEFAULT.type.body)
        elements = built.build()
        [polygon] = [e for e in elements if isinstance(e, Polygon)]
        self.assertTrue(rect.contains(polygon.rect), "the triangle stands in the room the chart was given")
        self.assertFalse([e for e in elements if isinstance(e, Chart)], "a drawn kind is not a PowerPoint chart")
        self.assertTrue(what)

    def test_a_drawn_chart_is_a_diagram_even_when_it_draws_nothing_else(self) -> None:
        with mock.patch.dict(DRAWN_KINDS, {"stub": lambda *args: None}):
            build({"type": "chart", "title": "A drawn chart", "chart": {"kind": "stub"}}).build()

    def test_a_kind_that_is_not_registered_is_refused_as_before(self) -> None:
        with self.assertRaises(PageTypeError):
            build({"type": "chart", "title": "A chart", "chart": {"kind": "stub", "categories": ["a"],
                                                                 "series": [{"name": "n", "values": [1]}]}})

    def test_a_drawn_chart_does_not_stand_over_a_tables_columns(self) -> None:
        rows = [{"cells": [{"chart": {"kind": "stub"}, "align_to": "orders"}]},
                {"cells": [{"table": [["Region", "Q1"], ["North", "12"]], "id": "orders"}]}]
        with mock.patch.dict(DRAWN_KINDS, {"stub": draw_a_triangle}), self.assertRaises(PageTypeError) as stopped:
            build({"type": "compose", "title": "Orders", "rows": rows})
        self.assertIn("align_to", str(stopped.exception))


if __name__ == "__main__":
    unittest.main()
