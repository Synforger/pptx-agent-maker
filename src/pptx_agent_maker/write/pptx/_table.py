"""The tables of a page: the cells, their bands, rules and padding.

Called by `_deck.add_page`.
"""

from __future__ import annotations

from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

from ...layout.parts.elements import BLANK_CELL, Table
from ...layout.tokens import MARK_FACE, Theme
from ._shapes import _colour
from ._words import _every_script, _leaded

#: 「スタイルなし・罫線なし」。PowerPoint が新しい表に付ける既定のスタイルは
#: **テーマの accent1 で見出しを塗る**ので、色の出どころが palette と 2 つに割れる。
NO_TABLE_STYLE = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"


def _table(slide, element: Table, theme: Theme) -> None:
    # 列の数は、区切りでない最初の行が言う (= 区切りは 1 つのセルの行)
    rows, columns = len(element.rows), len(next(row for r, row in enumerate(element.rows) if r not in element.bands))
    shape = slide.shapes.add_table(
        rows, columns, Emu(element.rect.left), Emu(element.rect.top),
        Emu(element.rect.width), Emu(element.rect.height),
    )
    table = shape.table
    _unstyle(table)
    for column, width in zip(table.columns, element.widths):
        column.width = Emu(width)
    # 部品を持つ表は行ごとの高さを書く (= 部品が字より高い行)。ほかの表は 1 段の高さで書き、字の折れは PowerPoint が伸ばす
    for row, height in zip(table.rows, element.heights or [theme.table_row_height()] * rows):
        row.height = Emu(height)
    plain = theme.table_look == "plain"
    # 結合したセルが上のセルの続きになる側: (行, 列) → 結合の先頭のセル
    joined = {(r + step, c): (r, c) for (r, c), count in element.spans.items() for step in range(1, count)}
    # 本文の縞は、区切りの行を数えずに続ける (= 区切りが入っても、縞の並びは同じ)
    above = 0
    for r, row in enumerate(element.rows):
        heading = bool(element.header and r == 0)
        if r in element.bands:
            above += 1
            _band(table, r, columns, row[0], element.bands[r], theme, plain)
            continue
        for c, value in enumerate(row):
            cell = table.cell(r, c)
            _pad(cell, theme)
            # 結合の続きのセルは、先頭のセルの地を持つ (= 結合したセルの地と字の色は上のセルの物)
            source = joined.get((r, c), (r, c))
            # 地の濃さを言ったセルは、資料の `shade_look` が作る段の地 (= 字の色も、その作り方が決める)
            shaded = source in element.shades
            ground = (theme.palette.shade(element.shades[source], theme.shade_look) if shaded
                      else theme.table_ground(heading, source[0] - above))
            cell.fill.solid()
            cell.fill.fore_color.rgb = _colour(ground)
            if plain:
                _rules(cell, theme, open_above=(r, c) in joined, open_below=(r + 1, c) in joined and (r, c) in joined)
            cell.text = value
            mark = source in element.marks
            # 字は地の上で読める方の色 (= 見出し行の地は案件の差し色。薄い差し色に白い字を決め打つと
            # 読めない見出しになった)
            ink = (theme.palette.shade_words(ground, theme.shade_look, theme.type.body) if shaded
                   else theme.palette.words_on(ground, theme.type.body, heading))
            _cell_words(cell, theme, bold=heading, colour=element.highlight.get(source) or ink, mark=mark,
                        centre=element.centre_values and c > 0)
    for r, c in element.blanks:
        _meant_blank(table.cell(r, c))
    for (r, c), count in element.spans.items():
        table.cell(r, c).merge(table.cell(r + count - 1, c))


def _pad(cell, theme: Theme) -> None:
    cell.margin_top = Emu(theme.spacing.cell_pad_y)
    cell.margin_bottom = Emu(theme.spacing.cell_pad_y)
    cell.margin_left = Emu(theme.spacing.cell_pad_x)
    cell.margin_right = Emu(theme.spacing.cell_pad_x)


def _cell_words(cell, theme: Theme, *, bold: bool, colour: str, mark: bool = False, centre: bool = False) -> None:
    # ⚠ **セルの文の行は、全部同じに書く。**改行を含む文は行ごとに別の段落になる。最初の段落にだけ
    # 大きさ・色・書体を付けていた間は、改行の後の行が pptx の既定の大きさ (= 18pt) で出た
    for paragraph in cell.text_frame.paragraphs:
        paragraph.alignment = PP_ALIGN.CENTER if centre else PP_ALIGN.LEFT
        _leaded(paragraph, theme.type.body, theme)
        if not paragraph.runs:
            # 字の無いセルの行の高さは、段落の終わりの大きさ (= 書かないと既定の 18pt) で決まる。空けたセルと結合の
            # 続きのセルが、行を字のあるセルより高くしない
            paragraph._p.get_or_add_endParaRPr().set("sz", str(round(theme.type.body * 100)))
        for run in paragraph.runs:
            run.font.size = Pt(theme.type.body)
            run.font.bold = bold
            run.font.name = MARK_FACE if mark else theme.type.family
            run.font.color.rgb = _colour(colour)
            if mark:
                _every_script(run, MARK_FACE)


def _band(table, r: int, columns: int, words: str, painted: tuple[str, str], theme: Theme, plain: bool) -> None:
    """A row that divides the table: one cell across every column, in bold.

    ⚠ **またぐ列の全部のセルに、地と罫線を書く。**またがれた側にも同じ地と罫線を持たせておくと、
    PowerPoint で区切りをセルに分け直しても、見た目が変わらない。
    """
    ground, ink = painted
    for c in range(columns):
        cell = table.cell(r, c)
        _pad(cell, theme)
        cell.fill.solid()
        cell.fill.fore_color.rgb = _colour(ground)
        if plain:
            _rules(cell, theme)
    first = table.cell(r, 0)
    if columns > 1:
        first.merge(table.cell(r, columns - 1))
    first.text = str(words)
    _cell_words(first, theme, bold=True, colour=ink)


def _meant_blank(cell) -> None:
    """Mark a cell the page left empty on purpose, so the check of blank cells does not count it.

    印はセルの拡張 (= `a:extLst`。セルの中の並びでは、字・性質の後ろ)。
    """
    tc = cell._tc
    extensions = tc.makeelement(qn("a:extLst"), {})
    extensions.append(extensions.makeelement(qn("a:ext"), {"uri": BLANK_CELL}))
    tc.append(extensions)


def _rules(cell, theme: Theme, *, open_above: bool = False, open_below: bool = False) -> None:
    """A rule on every side of a cell, in the colour of the rules (= `table_look = "plain"`).

    結合したセルの中には横の罫線を引かない (= 続きのセルの上と、最後の続きでないセルの下)。内側の辺は、
    辺ごと省かず「線なし」と書く (= 4 辺の並びを保つ)。結合の先頭のセルの下の辺は、結合したセル全体の下の辺
    (= LibreOffice は先頭のセルの辺を読み、PowerPoint は最後の続きのセルの辺を読む。同じ線を両方に書く)。

    ⚠ **罫線は地より前に書く。**セルの性質の中の並びは、左・右・上・下の線、それから地 (= schema の決め)。
    並びが違う file を PowerPoint は修復しようとする。
    """
    properties = cell._tc.get_or_add_tcPr()
    unruled = {"lnT": open_above, "lnB": open_below}
    for index, side in enumerate(("lnL", "lnR", "lnT", "lnB")):
        line = properties.makeelement(qn(f"a:{side}"), {"w": str(theme.spacing.hairline)})
        if unruled.get(side):
            line.append(line.makeelement(qn("a:noFill"), {}))
        else:
            fill = line.makeelement(qn("a:solidFill"), {})
            fill.append(fill.makeelement(qn("a:srgbClr"), {"val": theme.palette.rule}))
            line.append(fill)
        properties.insert(index, line)


def _unstyle(table) -> None:
    """Take PowerPoint's own style off the table so the palette is the only source of colour.

    ⚠ **表だけ色の出どころが別だった。**`add_table` の既定スタイルはテーマの accent1 で
    見出しを塗り、本文に縞を入れる。案件が `[theme]` で色を変えても表は追随せず、
    さらに見出しの文字色をこちらが決めているので、暗い字が濃い地に乗っていた。
    """
    properties = table._tbl.find(qn("a:tblPr"))
    for banding in ("firstRow", "bandRow"):
        properties.attrib.pop(banding, None)
    style = properties.find(qn("a:tableStyleId"))
    if style is None:
        style = properties.makeelement(qn("a:tableStyleId"), {})
        properties.append(style)
    style.text = NO_TABLE_STYLE
