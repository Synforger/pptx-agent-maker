"""The shapes of a page: fills, bars (= with the names and the voice they carry), ellipses, polygons, diamonds, ticks and figures, and the colour helper they share.

Called by `_deck.add_page`, and by `_words` and `_chart` for the colour and the fill.
"""

from __future__ import annotations

from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Emu, Pt

from ...layout.parts.elements import Bar, Diamond, Ellipse, Figure, Fill, Polygon, Tick
from ...layout.tokens import Theme

ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
#: 文字を持つ図形の形 → プリセット (= `page.SHAPES`)
PRESET = {"rect": MSO_SHAPE.RECTANGLE, "home": MSO_SHAPE.PENTAGON, "chevron": MSO_SHAPE.CHEVRON,
          "voice": MSO_SHAPE.ROUNDED_RECTANGULAR_CALLOUT}
#: The outline of a tick, as fractions of its square (= x, y from the top left): two strokes of one width at 45 degrees
TICK_OUTLINE = ((0.00, 0.52), (0.18, 0.34), (0.38, 0.54), (0.82, 0.10), (1.00, 0.28), (0.38, 0.90))


def _colour(value: str) -> RGBColor:
    return RGBColor.from_string(value)


def _plain(shape) -> None:
    """Take the theme's shape style off, so what is written here is all the shape has.

    ⚠ **図形はテーマの「図形のスタイル」を引いて生まれる** (= 影・線・文字色の参照)。影は
    `shadow.inherit = False` で止めてあるが、参照そのものは残り、LibreOffice はそれを読んで
    影を描く ― PowerPoint には無い影が、絵に焼いたときだけ全部の図形に付いていた。
    色と線はここが自分で書くので、参照ごと外す。
    """
    shape.shadow.inherit = False
    style = shape._element.find(qn("p:style"))
    if style is not None:
        shape._element.remove(style)


def _edge(shape, outline: str, theme: Theme, *, dashed: bool = False, heavy: bool = False) -> None:
    """The line round a shape, or none: every shape says which, so none inherits one."""
    if not outline:
        shape.line.fill.background()
        return
    shape.line.color.rgb = _colour(outline)
    shape.line.width = Emu(theme.strong_line if heavy else theme.spacing.hairline)
    if dashed:
        shape.line.dash_style = MSO_LINE_DASH_STYLE.DASH


def _fill(slide, element: Fill, theme: Theme) -> None:
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if element.rounded else MSO_SHAPE.RECTANGLE,
        Emu(element.rect.left), Emu(element.rect.top), Emu(element.rect.width), Emu(element.rect.height),
    )
    if element.rounded:
        # 角の丸みは短い辺に対する比で書く (= 既定のままだと、背の高いカードほど丸みが大きくなる)
        shape.adjustments[0] = min(theme.spacing.gap_s / min(element.rect.width, element.rect.height), 0.5)
    shape.fill.solid()
    shape.fill.fore_color.rgb = _colour(element.colour)
    _edge(shape, element.outline, theme, dashed=element.dashed, heavy=element.heavy)
    _plain(shape)
    # A shape with no text still carries an empty paragraph; give it nothing to
    # render rather than an empty run.
    shape.text_frame.paragraphs[0].text = ""


def _bar(slide, element: Bar, theme: Theme) -> None:
    """A shape with its words inside it (= one shape, so it moves as one)."""
    shape = slide.shapes.add_shape(
        PRESET[element.shape], Emu(element.rect.left), Emu(element.rect.top),
        Emu(element.rect.width), Emu(element.rect.height),
    )
    if element.shape == "voice":
        _voice(shape, element, theme)
        return
    if element.shape != "rect":
        # 尖りの深さはプリセットの調整値 (= 短い辺に対する比) で書く。既定のままだと、段の高さで
        # 深さが変わり、隣の段の切り欠きと噛み合わない
        shape.adjustments[0] = theme.spacing.chevron_point / min(element.rect.width,
                                                                 element.rect.height)
    if element.fill:
        shape.fill.solid()
        shape.fill.fore_color.rgb = _colour(element.fill)
    else:
        shape.fill.background()
    _edge(shape, element.outline, theme, dashed=element.dashed, heavy=element.heavy)
    _plain(shape)
    frame = shape.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.margin_left = frame.margin_right = Emu(theme.spacing.bar_pad_x)
    frame.margin_left = Emu(theme.spacing.bar_pad_x + element.lead)
    frame.margin_top = frame.margin_bottom = Emu(0)
    if element.words is not None:
        # 名前の下に段を持つ棒は、名前を上の余白の下から置く (= 段の上に名前が重ならない)
        frame.vertical_anchor = MSO_ANCHOR.TOP
        frame.margin_top = Emu(theme.spacing.bar_pad_y)
    if not element.text.strip():
        frame.paragraphs[0].text = ""  # never write an empty run
        return
    _name_lines(frame, element, theme, bold=element.bold)


def _name_lines(frame, element: Bar, theme: Theme, *, bold: bool | None) -> None:
    """Write the words of a shape, a paragraph to each line, every one set the same way.

    ⚠ **名前の中の改行は行ごとの段落にし、揃えは全部の段落に書く。**1 つの run に改行を入れると、
    2 行目からは揃えが段落の既定に戻る。`bold` が None なら太さは書かない (= 図形の既定のまま)。
    """
    for index, line in enumerate(element.text.split("\n")):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = ALIGN[element.align]
        run = paragraph.add_run()
        run.text = line
        run.font.size = Pt(element.size)
        run.font.bold = bold
        run.font.color.rgb = _colour(element.colour)
        run.font.name = theme.type.family


def _voice(shape, element: Bar, theme: Theme) -> None:
    """A speech bubble: its tail to the lower left, its words inside with the room of a box.

    尾の先はプリセットの調整値で書く (= 図形の真ん中からの、幅と高さに対する比)。先は左の角の丸みの内側、
    吹き出しの下の間隔 (= `gap_m`) の 3 分の 2 まで ― 誰の声かの字は、その間隔の下に置かれる (= `Page.voices`)。
    """
    s, rect = theme.spacing, element.rect
    shape.adjustments[0] = (2 * s.pad - rect.width / 2) / rect.width
    shape.adjustments[1] = (rect.height / 2 + s.gap_m * 2 / 3) / rect.height
    if element.fill:
        shape.fill.solid()
        shape.fill.fore_color.rgb = _colour(element.fill)
    else:
        shape.fill.background()
    _edge(shape, element.outline, theme)
    _plain(shape)
    frame = shape.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = Emu(s.pad)
    _name_lines(frame, element, theme, bold=None)


def _ellipse(slide, element: Ellipse, theme: Theme) -> None:
    """A circle, its ground let through as asked (= `a:alpha` on the fill), with a thin edge."""
    rect = element.rect
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, Emu(rect.left), Emu(rect.top), Emu(rect.width), Emu(rect.height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = _colour(element.colour)
    if element.clear:
        colour = shape.fill._xPr.find(qn("a:solidFill"))[0]
        colour.append(colour.makeelement(qn("a:alpha"), {"val": str(round((1 - element.clear) * 100000))}))
    _edge(shape, element.outline, theme)
    _plain(shape)
    shape.text_frame.paragraphs[0].text = ""


def _polygon(slide, element: Polygon, theme: Theme) -> None:
    """A shape of straight edges through the points, written by python-pptx's freeform builder (= its own `a:custGeom`).

    頂点は頁の上の位置のまま (= 倍率 1、原点 0) で渡すので、書かれた図形の枠は `element.rect` と一致する。
    """
    first, *others = element.points
    builder = slide.shapes.build_freeform(first[0], first[1], scale=1.0)
    builder.add_line_segments(others, close=True)
    shape = builder.convert_to_shape()
    shape.fill.solid()
    shape.fill.fore_color.rgb = _colour(element.colour)
    _edge(shape, element.outline, theme)
    _plain(shape)
    shape.text_frame.paragraphs[0].text = ""


def _diamond(slide, element: Diamond) -> None:
    """A square turned 45 degrees, its corners touching the sides of the square given.

    ⚠ **菱形のプリセットを使わない。**矩形を回すだけなら、図形の種類は頁のほかの物と
    同じ 1 つのまま (= プリセットを増やさない)。
    """
    side = round(element.rect.width / 2 ** 0.5)
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Emu(element.rect.left + (element.rect.width - side) // 2),
        Emu(element.rect.top + (element.rect.height - side) // 2),
        Emu(side), Emu(side),
    )
    shape.rotation = 45
    shape.fill.solid()
    shape.fill.fore_color.rgb = _colour(element.colour)
    shape.line.fill.background()
    _plain(shape)
    shape.text_frame.paragraphs[0].text = ""


def _tick(slide, element: Tick) -> None:
    """A tick filling the square given, as a shape with its own path (`a:custGeom`).

    Drawn rather than typed: the character U+2714 is missing from some fonts and changes shape in others.
    """
    rect = element.rect
    first, *others = (f'<a:pt x="{round(rect.width * x)}" y="{round(rect.height * y)}"/>' for x, y in TICK_OUTLINE)
    path = (f'<a:custGeom {nsdecls("a")}><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
            f'<a:rect l="0" t="0" r="r" b="b"/><a:pathLst><a:path w="{rect.width}" h="{rect.height}">'
            f'<a:moveTo>{first}</a:moveTo>{"".join(f"<a:lnTo>{point}</a:lnTo>" for point in others)}'
            '<a:close/></a:path></a:pathLst></a:custGeom>')
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(rect.left), Emu(rect.top), Emu(rect.width), Emu(rect.height))
    properties = shape._element.spPr
    properties.replace(properties.find(qn("a:prstGeom")), parse_xml(path))
    shape.name = f"Freeform {shape.shape_id - 1}"
    shape.fill.solid()
    shape.fill.fore_color.rgb = _colour(element.colour)
    shape.line.fill.background()
    _plain(shape)
    shape.text_frame.paragraphs[0].text = ""


def _figure(slide, element: Figure) -> None:
    picture = slide.shapes.add_picture(
        str(element.source), Emu(element.rect.left), Emu(element.rect.top),
        Emu(element.rect.width), Emu(element.rect.height),
    )
    # ⚠ python-pptx は素材の file 名を代替テキストに入れる。頁には見えないが、渡したデッキを
    # 開けば読める ― 案件の素材名が先方に届く経路なので置かない。
    picture._element.nvPicPr.cNvPr.attrib.pop("descr", None)
