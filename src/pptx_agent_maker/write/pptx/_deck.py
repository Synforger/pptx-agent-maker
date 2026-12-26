"""The deck and its pages: a new deck, one slide per declared page, the page number and the save.

Called by `write/__init__` (= `new_deck`, `add_page`, `save`).
"""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Emu

from ...layout.parts.elements import (Bar, Chart, Diamond, Element, Ellipse, Figure, Fill, Line, Polygon, shape_name,
                                      Table, Text, Tick)
from ...layout.tokens import DEFAULT, Theme
from ..lines import write_line
from ..properties import write_properties
from ._shapes import _bar, _diamond, _ellipse, _figure, _fill, _polygon, _tick
from ._words import _text
from ._chart import _chart
from ._table import _table

#: 頁番号の欄の id。何の欄かは `type` が言い、id は欄を見分けるだけ (= どの頁も同じ値でよい)
NUMBER_FIELD = "{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}"


def new_deck(theme: Theme = DEFAULT) -> Presentation:
    """An empty deck at the theme's slide size."""
    deck = Presentation()
    deck.slide_width = Emu(theme.slide.width)
    deck.slide_height = Emu(theme.slide.height)
    return deck


def add_page(deck: Presentation, elements: list[Element], theme: Theme = DEFAULT):
    """Place one declared page onto a new slide.

    要素が書いた図形は全部、名前が `pam:<印か部品の名前>:<位置>:<番号>` になる (= 検査と取り込みが pptx の上で読む。
    `shape_name`)。1 つの要素が書く図形が 2 つ以上でも、グループの中の図形も、どれも同じ名前になる。
    """
    slide = deck.slides.add_slide(deck.slide_layouts[6])  # 6 = blank
    for number, element in enumerate(elements, start=1):
        first = len(slide.shapes)
        if isinstance(element, Fill):
            _fill(slide, element, theme)
        elif isinstance(element, Bar):
            _bar(slide, element, theme)
        elif isinstance(element, Diamond):
            _diamond(slide, element)
        elif isinstance(element, Tick):
            _tick(slide, element)
        elif isinstance(element, Line):
            write_line(slide, element, theme)
        elif isinstance(element, Ellipse):
            _ellipse(slide, element, theme)
        elif isinstance(element, Polygon):
            _polygon(slide, element, theme)
        elif isinstance(element, Text):
            _text(slide, element, theme)
        elif isinstance(element, Figure):
            _figure(slide, element)
        elif isinstance(element, Table):
            _table(slide, element, theme)
        elif isinstance(element, Chart):
            _chart(slide, element, theme)
        _name(list(slide.shapes)[first:], shape_name(element.label(), element.where, number))
    if theme.under.number:
        _number(slide, theme)
    return slide


def _name(shapes, name: str) -> None:
    """Give each of `shapes`, and each shape inside a group among them, `name`."""
    for shape in shapes:
        shape.name = name
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            _name(list(shape.shapes), name)


def _number(slide, theme: Theme) -> None:
    """The page's number, as the placeholder the layout keeps for it.

    書くのは「レイアウトのこの枠を、この頁も持つ」ということだけ。位置・大きさ・字の見た目は何も書かず、
    レイアウトから継ぐ (= テンプレートから複製した頁の番号と同じ所に、同じ見た目で出る)。番号そのものは
    開いた側が入れる。

    ⚠ **枠の名乗りは、レイアウトの物をそのまま写す** (= `type` と `idx`)。食い違うと、頁の枠はレイアウトの
    枠と結び付かず、位置を持たない図形になる。
    """
    shape = parse_xml(
        f'<p:sp {nsdecls("p", "a")}><p:nvSpPr>'
        f'<p:cNvPr id="{slide.shapes._next_shape_id}" name="Slide Number"/>'
        '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr><p:ph/></p:nvPr></p:nvSpPr><p:spPr/>'
        f'<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:fld id="{NUMBER_FIELD}" type="slidenum">'
        '<a:rPr lang="en-US"/><a:t>\u2039#\u203a</a:t></a:fld><a:endParaRPr lang="en-US"/></a:p></p:txBody>'
        "</p:sp>")
    held = shape.find(f'.//{qn("p:ph")}')
    for name, value in theme.under.number:
        held.set(name, value)
    slide.shapes._spTree.insert_element_before(shape, "p:extLst")


def save(deck: Presentation, path: Path | str) -> Path:
    """Write the deck out, with the properties of its own pages, and hand back where it landed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    deck.save(str(path))
    write_properties(path)
    return path
