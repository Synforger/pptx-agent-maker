"""The words of a page: the text frames, their leading and bullets, the names inside a bar and the voice of a callout.

Called by `_deck.add_page`, and by `_chart` and `_table` for the words they carry.
"""

from __future__ import annotations

from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

from ...layout.parts.elements import bullet_indent, Lead, Text, TEXT_INSET_Y
from ...layout.tokens import DEFAULT, Theme
from ._shapes import _colour, ALIGN

def _text(slide, element: Text, theme: Theme) -> None:
    if not element.text.strip():
        return  # never write an empty run
    box = slide.shapes.add_textbox(
        Emu(element.rect.left), Emu(element.rect.top),
        Emu(element.rect.width), Emu(element.rect.height),
    )
    frame = box.text_frame
    # 隣の物に付く名前と、段の間の向きは折り返さない。線表の名前と向きは枠の余白も取らない
    # (= 測った幅がそのまま使える幅。向きは狭い列に 1 文字で立つ)
    frame.word_wrap = element.kind not in {"label", "marker", "code"}
    if not frame.word_wrap:
        # ⚠ **折り返さない枠は、枠を字に合わせない。**python-pptx が文字の枠に付ける既定 (= 字に合わせて
        # 枠を直す) を残していた間は、全角の短い名前が 1 文字ずつ縦に折れた ― 全角だけの名前は枠の幅が
        # 字の幅ちょうどで、LibreOffice はその幅で折る (= 焼いた絵で出た。PowerPoint では折れない)
        frame.auto_size = MSO_AUTO_SIZE.NONE
    if element.kind in {"label", "lane", "marker"}:
        frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = Emu(0)
    elif element.kind == "outline_mark":
        # 目次の小項目の印は、 隣の字の箱と同じ高さに乗るよう上下の余白を残し、 左右だけ 0 にする
        frame.margin_left = frame.margin_right = Emu(0)
    elif theme.spacing.text_inset != DEFAULT.spacing.text_inset:
        # ⚠ **詰めた使い方では、枠の左右の余白を数えたとおりに書く。**書かなければ pptx の既定 (= 手元で
        # 読ませる資料の値) のままで、字の入る幅が道具の数えた幅より狭く、狭い箱で見積もりより 1 行多く折れた
        frame.margin_left = frame.margin_right = Emu(theme.spacing.text_inset)
    if element.kind == "diagram_text":
        # ⚠ **図に添える言葉の枠は、上下の余白を持たない。**置く側は枠の高さを字の行の高さだけで数え、枠を
        # 字の塊そのものとして線や点に寄せる。余白を残すと字が枠の上端から下がり、横の線の上の言葉が線に乗った
        frame.margin_top = frame.margin_bottom = Emu(0)
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE if element.middle or element.kind in {
        "band_text", "title", "caption", "label", "lane", "stage", "marker", "numbered_number"} else MSO_ANCHOR.TOP
    # 題は、乗るレイアウトに題の枠が在れば、その枠として書く (= 色・書体・太さはテンプレートのもの)
    titled = element.kind == "title" and theme.under.title
    for index, line in enumerate(element.text.split("\n")):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = ALIGN[element.align]
        _leaded(paragraph, element.size, theme)
        if element.bullets:
            _bulleted(paragraph, element.size)
        if element.lead:
            _hung(paragraph, element.lead, theme, first=index == 0)
        # 頭の字の後ろの tab は、続く字と同じ書式の run にする (= 行の高さを続く字のまま保つ)
        for words in ("\t", line) if element.lead and index == 0 else (line,):
            run = paragraph.add_run()
            run.text = words
            run.font.size = Pt(element.size)
            if titled:
                continue
            run.font.bold = element.bold
            run.font.color.rgb = _colour(element.colour)
            run.font.name = element.family or theme.type.family
    if titled:
        _as_title(box, theme)


def _leaded(paragraph, size: float, theme: Theme) -> None:
    """Set the paragraph's line spacing to the line height the layout counted, when the deck or the use wrote one.

    ⚠ **書いた資料では、行間を書体に任せない。**見積りは `leading` の倍率で数えるので、書体の 1 行が
    それより高いと箱から溢れ、低いと箱が背高になる。書かなければ今までどおり書体任せ (= 既存の資料は動かない)。
    """
    if theme.type.leading_set:
        paragraph.line_spacing = Pt(round(size * theme.type.leading_set, 2))


def _bulleted(paragraph, size: float) -> None:
    """Make a paragraph a bullet: a dot in front, and the lines it wraps onto stand in with the words.

    ⚠ **点は段落の書式で書く** (= 字で入れない)。字で入れた点は、折り返した行が点の下へ回り込み、人が
    PowerPoint で行を足しても点が付かない。字下げの幅は数える側と同じ (= `bullet_indent`)。
    """
    properties = paragraph._p.get_or_add_pPr()
    indent = bullet_indent(size)
    properties.set("marL", str(indent))
    properties.set("indent", str(-indent))
    properties.append(properties.makeelement(qn("a:buChar"), {"char": "\u2022"}))


def _hung(paragraph, lead: Lead, theme: Theme, *, first: bool) -> None:
    """Stand a paragraph in by the lead's width, and on the first one set the lead in front of the words.

    1 行目は字下げを負にして枠の左端から始め、頭の字の run の後ろの tab で、続く字を字下げの位置へ送る
    (= tab の位置も同じ幅に書く。書かなければ、頭の字が少しでも長く描かれた時に既定の tab の位置まで飛ぶ)。
    折れた行と 2 つめからの段落は字下げの位置に揃う。

    ⚠ **頭の字は、題の枠として書く時も書式を run に直に書く** (= 大きさ・色・太さ・書体)。題の枠の書式は
    テンプレートから継ぐので、書かなければ頭の字が題と同じ大きさと色になる。
    """
    properties = paragraph._p.get_or_add_pPr()
    properties.set("marL", str(lead.width))
    if not first:
        return
    properties.set("indent", str(-lead.width))
    tabs = properties.makeelement(qn("a:tabLst"), {})
    tabs.append(tabs.makeelement(qn("a:tab"), {"pos": str(lead.width), "algn": "l"}))
    properties.append(tabs)
    run = paragraph.add_run()
    run.text = lead.text
    run.font.size = Pt(lead.size)
    run.font.bold = True
    run.font.color.rgb = _colour(lead.colour)
    run.font.name = theme.type.family


def _as_title(box, theme: Theme) -> None:
    """Turn a text box into the page's title placeholder, keeping the place and the size it was given.

    ⚠ **継ぐのは見た目だけ** (= 色・書体・太さ・地)。位置と大きさ、折り返し、縦の寄せ、枠の余白はここが
    書く ― 道具が行を数えて帯の高さを取った、その同じ枠に字が入るように。書かなければレイアウトの
    題の枠の値を継ぎ、数えた行と実際の行が食い違う。
    """
    box.text_frame.auto_size = MSO_AUTO_SIZE.NONE
    shape = box._element
    # ⚠ python-pptx は既定と同じ余白を書き出さない。書かれない値はレイアウトから継ぐので、直に書く
    body = shape.txBody.find(qn("a:bodyPr"))
    for side, inset in (("lIns", theme.spacing.text_inset), ("tIns", TEXT_INSET_Y),
                        ("rIns", theme.spacing.text_inset), ("bIns", TEXT_INSET_Y)):
        body.set(side, str(inset))
    shape.nvSpPr.cNvPr.set("name", "Title")
    held = shape.nvSpPr.cNvSpPr
    held.attrib.pop("txBox", None)
    held.append(held.makeelement(qn("a:spLocks"), {"noGrp": "1"}))
    shape.nvSpPr.nvPr.append(shape.nvSpPr.nvPr.makeelement(qn("p:ph"), {"type": "title"}))
    for own in ("a:prstGeom", "a:noFill"):
        found = shape.spPr.find(qn(own))
        if found is not None:
            shape.spPr.remove(found)


def _every_script(run, face: str) -> None:
    """Name the face for every script a run may be set in, not the Latin one alone.

    ⚠ **印の字 (= ○ ✓ △) を、PowerPoint は欧文の書体で置くとは限らない。**東アジアの書体か記号の
    書体に回されると、名指ししていない側はテーマの書体になり、その書体に字形が無ければ別の書体へ
    落ちる。3 つとも名指しして、どこで開いても同じ字形にする。

    並びは決まっている (= `latin` `ea` `cs` `sym`)。順を違えた file を PowerPoint は修復しようとする。
    """
    properties = run._r.get_or_add_rPr()
    latin = properties.find(qn("a:latin"))
    east = properties.makeelement(qn("a:ea"), {"typeface": face})
    symbol = properties.makeelement(qn("a:sym"), {"typeface": face})
    latin.addnext(east)
    east.addnext(symbol)
