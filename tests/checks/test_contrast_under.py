"""The ground a word stands on is what is under its middle: a freeform's own outline, and a chart's own fill.

⚠ **曲がりのある形の外接矩形は、形の外の角まで含む。**三角形の外の角に置いた濃い字を、三角形の濃い塗りの上と取り違えると、
白い地に濃い字という読める組を「溶ける」と言う。逆に、グラフの部品が自分の地 (= 白) を塗っていれば、その上の白い字は、
グラフの下の暗い図形ではなくグラフの白の上に在る。
"""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Emu, Pt

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from checks.test_chart_words import ADeckWithAChart  # noqa: E402
from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker._common.slide import Shape, read  # noqa: E402
from pptx_agent_maker.checks._internal.outline import contours, covers  # noqa: E402
from pptx_agent_maker.checks.rules import contrast  # noqa: E402

#: the triangle: (500000, 500000) across and down, 2000000 each way, the right angle at its top left
LEFT, TOP, SIDE = 500000, 500000, 2000000
DARK, LIGHT = RGBColor(0x1A, 0x1A, 0x1A), RGBColor(0xFF, 0xFF, 0xFF)
#: a word's middle at the far corner of the triangle's rectangle (= outside the triangle), and near its right angle
OUTSIDE, INSIDE = (LEFT + SIDE - 600000, TOP + SIDE - 400000), (LEFT + 300000, TOP + 300000)


def words_at(slide, where: tuple[int, int], text: str, colour: RGBColor = DARK) -> None:
    """A box whose middle is at `where`, holding one run of this colour (= 14 pt, which asks for the floor of 4.5)."""
    box = slide.shapes.add_textbox(Emu(where[0] - 500000), Emu(where[1] - 150000), Emu(1000000), Emu(300000))
    run = box.text_frame.paragraphs[0].add_run()
    run.text = text
    run.font.size = Pt(14)
    run.font.color.rgb = colour


class Fixtures(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def deck(self, place, name: str = "deck.pptx") -> Path:
        deck = Presentation()
        deck.slide_width, deck.slide_height = Emu(DEFAULT.slide.width), Emu(DEFAULT.slide.height)
        place(deck.slides.add_slide(deck.slide_layouts[6]))
        deck.save(str(self.dir / name))
        return self.dir / name

    def said(self, deck: Path) -> list[str]:
        return [found.what.split("'")[1] for found in contrast.run(deck, {})]


class TheGroundUnderAFreeform(Fixtures):
    def triangle(self, slide, *, edit=None):
        """A dark right triangle (= a freeform of straight lines) with its right angle at the top left."""
        builder = slide.shapes.build_freeform(0, 0, scale=1.0)
        builder.add_line_segments([(SIDE, 0), (0, SIDE)], close=True)
        shape = builder.convert_to_shape(Emu(LEFT), Emu(TOP))
        shape.fill.solid()
        shape.fill.fore_color.rgb = DARK
        if edit:
            edit(shape._element)
        return shape

    def page(self, edit=None, spots=((OUTSIDE, "beyond the slope"), (INSIDE, "on the dark"))) -> Path:
        def place(slide):
            self.triangle(slide, edit=edit)
            for where, text in spots:
                words_at(slide, where, text)
        return self.deck(place)

    def test_a_word_in_the_corner_of_the_rectangle_outside_the_polygon_is_on_the_page_not_on_it(self) -> None:
        self.assertEqual(["on the dark"], self.said(self.page()))

    def test_a_mirrored_polygon_is_read_mirrored(self) -> None:
        def mirror(element):
            element.spPr.xfrm.set("flipH", "1")
        low_right = ((LEFT + 1800000, TOP + 1500000), "low right")
        self.assertEqual([], self.said(self.page(spots=(low_right,))))
        self.assertEqual(["low right"], self.said(self.page(mirror, spots=(low_right,))))

    def test_a_polygon_with_a_curve_and_a_turned_one_are_read_by_their_rectangle(self) -> None:
        def curve(element):
            for step in element.spPr.iter("{http://schemas.openxmlformats.org/drawingml/2006/main}lnTo"):
                step.tag = step.tag.replace("lnTo", "quadBezTo")

        def turn(element):
            element.spPr.xfrm.set("rot", "2700000")
        for name, edit in (("curve", curve), ("turned", turn)):
            with self.subTest(name):
                self.assertEqual(["beyond the slope", "on the dark"], sorted(self.said(self.page(edit))))


class WhereAPointLies(unittest.TestCase):
    def shape(self, path: str, *, size: int = 1000, attributes: str = "") -> Shape:
        xml = (f'<p:nvSpPr/><p:spPr><a:xfrm{attributes}><a:off x="100" y="200"/><a:ext cx="{size}" cy="{size}"/></a:xfrm>'
               f'<a:custGeom><a:pathLst><a:path w="{size}" h="{size}">{path}</a:path></a:pathLst></a:custGeom></p:spPr>')
        return Shape("sp", 100, 200, size, size, xml)

    def point(self, x: int, y: int) -> str:
        return f'<a:pt x="{x}" y="{y}"/>'

    def u_shape(self, **keys) -> Shape:
        """A U: two arms up from a foot, a notch between them."""
        points = [(0, 0), (300, 0), (300, 600), (700, 600), (700, 0), (1000, 0), (1000, 1000), (0, 1000)]
        steps = f"<a:moveTo>{self.point(*points[0])}</a:moveTo>" + "".join(
            f"<a:lnTo>{self.point(*point)}</a:lnTo>" for point in points[1:]) + "<a:close/>"
        return self.shape(steps, **keys)

    def test_a_point_in_the_notch_of_a_u_is_off_the_shape_and_one_in_its_arms_is_on_it(self) -> None:
        shape = self.u_shape()
        self.assertTrue(covers(shape, 100 + 150, 200 + 300), "in the left arm")
        self.assertTrue(covers(shape, 100 + 850, 200 + 300), "in the right arm")
        self.assertTrue(covers(shape, 100 + 500, 200 + 800), "in the foot")
        self.assertFalse(covers(shape, 100 + 500, 200 + 300), "in the notch")
        self.assertFalse(covers(shape, 100 + 1100, 200 + 300), "beyond the rectangle")

    def test_the_path_is_scaled_from_its_own_size_to_the_shape(self) -> None:
        small = self.shape(f"<a:moveTo>{self.point(0, 0)}</a:moveTo><a:lnTo>{self.point(10, 0)}</a:lnTo>"
                           f"<a:lnTo>{self.point(0, 10)}</a:lnTo><a:close/>", size=1000)
        small = Shape("sp", 100, 200, 1000, 1000, small.xml.replace('<a:path w="1000" h="1000">', '<a:path w="10" h="10">'))
        self.assertTrue(covers(small, 100 + 200, 200 + 200))
        self.assertFalse(covers(small, 100 + 800, 200 + 800))

    def test_a_shape_that_is_no_freeform_is_its_rectangle(self) -> None:
        plain = Shape("sp", 0, 0, 100, 100, '<a:xfrm><a:off x="0" y="0"/><a:ext cx="100" cy="100"/></a:xfrm>')
        self.assertIsNone(contours(plain))
        self.assertTrue(covers(plain, 99, 99))
        self.assertFalse(covers(plain, 101, 50))

    def test_a_shape_with_a_curve_or_a_turn_is_not_read_as_a_polygon(self) -> None:
        self.assertIsNone(contours(self.shape(f"<a:moveTo>{self.point(0, 0)}</a:moveTo><a:cubicBezTo>"
                                              f"{self.point(1, 1)}{self.point(2, 2)}{self.point(3, 3)}</a:cubicBezTo>")))
        self.assertIsNone(contours(self.u_shape(attributes=' rot="5400000"')))
        self.assertIsNotNone(contours(self.u_shape(attributes=' rot="0"')))


class TheGroundUnderAChart(ADeckWithAChart):
    FRAME = (Emu(1000000), Emu(1000000), Emu(5000000), Emu(3000000))

    def deck_with(self, area: str | None, words: RGBColor, panel: RGBColor = DARK) -> Path:
        """A panel, a chart over it (= `area` is the chart's own `c:spPr`, or None for none), and words over the chart."""
        deck = Presentation(str(self.chart(frame=self.FRAME)))
        slide = deck.slides[0]
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(500000), Emu(500000), Emu(6000000), Emu(4000000))
        shape.fill.solid()
        shape.fill.fore_color.rgb = panel
        tree = slide.shapes._spTree
        tree.remove(shape._element)
        tree.insert(2, shape._element)
        words_at(slide, (2000000, 2000000), "words on the chart", words)
        placed = Path(self.tmp.name) / "placed.pptx"
        deck.save(str(placed))
        if area is None:
            return placed
        out = Path(self.tmp.name) / "filled.pptx"
        with zipfile.ZipFile(placed) as source, zipfile.ZipFile(out, "w") as target:
            for item in source.infolist():
                data = source.read(item)
                if re.fullmatch(r"ppt/charts/chart\d+\.xml", item.filename):
                    data = data.decode().replace("</c:chart>", f"</c:chart><c:spPr>{area}</c:spPr>", 1).encode()
                target.writestr(item, data)
        return out

    def said(self, deck: Path) -> list[str]:
        return [found.what.split("'")[1] for found in contrast.run(deck, {})]

    def test_a_chart_that_paints_white_is_the_ground_of_the_words_over_it(self) -> None:
        white = '<a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>'
        self.assertEqual(["words on the chart"], self.said(self.deck_with(white, LIGHT)))
        self.assertEqual([], self.said(self.deck_with(white, DARK)), "dark words on the chart's own white")

    def test_a_chart_that_paints_nothing_leaves_the_ground_under_it(self) -> None:
        for name, area in (("no spPr", None), ("noFill", "<a:noFill/>")):
            with self.subTest(name):
                self.assertEqual([], self.said(self.deck_with(area, LIGHT)), "white words on the dark panel under it")
                self.assertEqual(["words on the chart"], self.said(self.deck_with(area, DARK)))

    def test_a_chart_that_paints_dark_is_dark_over_a_light_panel(self) -> None:
        dark = '<a:solidFill><a:srgbClr val="1A1A1A"/></a:solidFill>'
        self.assertEqual(["words on the chart"], self.said(self.deck_with(dark, DARK, panel=LIGHT)))

    def test_a_chart_that_paints_a_gradient_is_not_guessed(self) -> None:
        gradient = ('<a:gradFill><a:gsLst><a:gs pos="0"><a:srgbClr val="FFFFFF"/></a:gs>'
                    '<a:gs pos="100000"><a:srgbClr val="000000"/></a:gs></a:gsLst></a:gradFill>')
        self.assertEqual([], self.said(self.deck_with(gradient, LIGHT)))

    def test_the_fill_of_an_axis_is_not_the_fill_of_the_chart(self) -> None:
        deck = self.deck_with(None, LIGHT)
        out = Path(self.tmp.name) / "axis.pptx"
        with zipfile.ZipFile(deck) as source, zipfile.ZipFile(out, "w") as target:
            for item in source.infolist():
                data = source.read(item)
                if re.fullmatch(r"ppt/charts/chart\d+\.xml", item.filename):
                    data = data.decode().replace("<c:crossAx", '<c:spPr><a:solidFill><a:srgbClr val="FFFFFF"/>'
                                                                    "</a:solidFill></c:spPr><c:crossAx", 1).encode()
                target.writestr(item, data)
        self.assertIn("<c:spPr><a:solidFill>", read(out)[0].charts[0], "the fixture no longer paints an axis")
        self.assertEqual([], self.said(out), "white words on the dark panel: the chart paints nothing of its own")


if __name__ == "__main__":
    unittest.main()
