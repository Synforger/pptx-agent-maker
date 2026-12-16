"""The boxes of a page that hold things: cards, panels, a figure, a chart, a table (= the `Page` methods that take a rect and fill it).

`Page` が継ぐ。
"""

from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

from ...geometry import Rect
from ...tokens import Band, Blank, Merge, divides, merged_rows
from ..elements import Chart, Figure, Fill, Mark, Shade, Table, Text, TEXT_INSET_Y
from ..look import Style, TONES
from ._kinds import Card, Panel, card_text, Held, LaidTable, PageFullError


class _Holders:
    """The boxes that hold other things: cards, panels, a figure, a chart and a table."""

    def boxes(self, rect: Rect, cards: list[Card], *, gap: int | None = None, top: bool = False,
              words: int | None = None) -> None:
        """Cards side by side inside an area you already divided off.

        地の色は箱ごとの `tone` (= `TONES`)。薄い地の箱は枠を持つ (= `ground`)。アイコンの
        在る箱は、左上にアイコン、文字はその右に置く。`card_look = "outlined"` の資料では、色を運ぶ箱は
        地ではなく枠と見出しの字で色を言い、角を丸め、字を縦の中央に置く (= `outlined_look`)。
        `top` は、どの資料でも字を箱の中の上端から置く (= 入れ物の見出しと同じ式。入れ物と並ぶカードの見出しが
        入れ物の見出しと同じ高さに並ぶ。札は 1 行なので中央のまま)。
        `words` は、字の枠を箱の内側の上端からその高さで止める (= 字の下に段を持つ箱。書かなければ内側の下端まで)。
        枠が下端まで伸びると、PowerPoint で下の段のグラフを押した時に字の枠が選ばれる。

        見出しも本文も省ける (= 本文だけのカード、空のカード)。`align = "center"` は字を中央寄せにし、
        本文の各行を「•」の行にもできる。札 (= `tag`) は薄い灰の地に、色の役の色の枠と太字を 1 行で置く。

        ⚠ **見出しの高さは字数で決める。**比で割っていた間は、2 行に折り返した見出しが
        本文の上に乗った (= 焼いて初めて出た。枠の中に収まっているので検査は通る)。
        """
        t, s, p = self.theme.type, self.theme.spacing, self.theme.palette
        columns = rect.columns(len(cards), gap if gap is not None else s.gap_m)
        for card, said in zip(columns, cards):
            heading, body = said.heading, said.body
            # 見出しと本文は同じ色の字 ― 本文があれば本文 (= 小さい方、太字でない)、無ければ太字の見出し
            size = (t.body, False) if body else (t.heading, True)
            outlined = self.theme.card_look == "outlined"
            look, head_ink = self.outlined_look(said.style, *size) if outlined else (self.look(said.style, *size), None)
            ink = look.ink
            if said.tag:
                # 札: 地は薄い灰、枠と字は色の役の色 (= 塗りのカードの資料でも同じ見た目)
                mark, ink = self.outlined_look(said.style, t.tag, True)
                head_ink = ink
                self.elements.append(Fill("box", card, p.wash, outline=mark.outline,
                                          heavy=mark.heavy, rounded=outlined))
            else:
                self.elements.append(Fill("box", card, look.fill, outline=look.outline,
                                          dashed=look.dashed, heavy=look.heavy, rounded=outlined))
            inner = card.inset(s.pad)
            if said.style.icon:
                # ⚠ アイコンは頁の図解に数えない (= 図の要る頁が、アイコンだけで通らないように)
                source, aspect = said.style.icon
                square = Rect(inner.left, inner.top, s.icon, s.icon)
                self.elements.append(Figure("icon", square.fit(aspect), Path(source), aspect))
                inner = inner.inset(left=s.icon + s.gap_s)
            if words is not None:
                inner = Rect(inner.left, inner.top, inner.width, min(words, inner.height))
            head_ink = ink if head_ink is None else head_ink
            align = "center" if said.tag else said.align
            head_tall, body_tall = card_text(self.theme, said, max(inner.width - 2 * s.text_inset, 1))
            # 字が 1 つだけ (= 札、本文だけ、見出しだけ) なら、字の枠は箱の内側いっぱいで、縦の中央揃えが置く
            middle = outlined and not top
            alone = (middle or said.tag) and not (heading and body)
            if alone:
                head = rest = inner
            elif middle:
                # 字の塊 (= 見出しと本文) の真ん中を、箱の真ん中に置く
                total = head_tall + (s.gap_s if head_tall and body_tall else 0) + body_tall
                # 字の頭は枠の上端から `TEXT_INSET_Y` 下がるので、そのぶん枠を上げて塊の真ん中を箱の真ん中に合わせる
                start = inner.top + max((inner.height - total) // 2, 0) - TEXT_INSET_Y
                head = Rect(inner.left, start, inner.width, head_tall)
                rest = Rect(inner.left, head.bottom + (s.gap_s if head_tall else 0), inner.width, body_tall)
            elif body and heading:
                head, rest = inner.split_top(min(head_tall, max(inner.height - s.gap_s, 1)), gap=s.gap_s)
            else:
                head = rest = inner
            if body:
                self.elements.append(Text("box_body", rest, body, t.body, ink, align=align, bullets=said.bullets,
                                          middle=alone))
            if heading:
                self.elements.append(Text("box_heading", head, heading, t.tag if said.tag else t.heading, head_ink,
                                          bold=True, align=align, middle=alone))

    def _panel_heading_height(self, panel: Panel, width: int) -> int:
        """How tall the heading of a panel stands at this width of its inside (= 0 without one)."""
        if not panel.heading:
            return 0
        room = max(width - 2 * self.theme.spacing.text_inset, 1)
        return self.theme.wrapped_height(panel.heading, room, self.theme.type.heading, bold=True)

    def panel_head(self, panel: Panel, width: int) -> int:
        """How far under the top of a panel's inside the rows it holds begin (= 0 for a panel without a heading).

        `width` は箱の中の幅 (= 箱の幅から左右の `pad` を引いた幅)。置く側 (= `panel`) と、段の高さを数える側
        (= `compose`) が同じ数を使う。線は字の塊のすぐ下に引く (= 字の頭は枠の上端から `TEXT_INSET_Y` 下がる)。
        """
        tall = self._panel_heading_height(panel, width)
        if not tall:
            return 0
        s = self.theme.spacing
        return tall + (TEXT_INSET_Y + s.hairline if panel.rule else 0) + s.gap_s

    def panel(self, rect: Rect, panel: Panel) -> Rect:
        """A box that holds others, with its heading in the top left corner; the room left inside it.

        見た目は資料の `card_look` に従い、カードと同じ決まりを読む (= `outlined_look` / `look`)。
        `outlined` の資料では、色を運ぶ役の箱は色のごく薄い地に色の枠と見出し、角は丸い。塗りの資料では、
        役の地を塗る。見出しは大きさがカードの見出しの役で太字、色は箱の字の色。`rule` の線は見出しの色で、
        太さは細い線。返すのは中に段を割る枠 (= 見出しと線の下)。

        ⚠ **箱の中の字の色は、箱の地で決まらない。**ここで返す枠に置かれる字が読めるかは `reads_ink` が言う。
        """
        t, s = self.theme.type, self.theme.spacing
        outlined = self.theme.card_look == "outlined"
        # 見出しの下に字が置かれる箱なので、地は本文の大きさの字で決める (= 同じ地の字は小さい方で渡す)
        look, head_ink = (self.outlined_look(panel.style, t.body, False) if outlined
                          else (self.look(panel.style, t.body, False), None))
        if head_ink is None:
            head_ink = look.ink
        self.elements.append(Fill("panel", rect, look.fill, outline=look.outline,
                                  dashed=look.dashed, heavy=look.heavy, rounded=outlined))
        inner = rect.inset(s.pad)
        tall = self._panel_heading_height(panel, inner.width)
        head = self.panel_head(panel, inner.width)
        if head >= inner.height:
            raise PageFullError(
                f"a panel has {inner.height} EMU of height inside and its heading takes {head} — nothing is "
                "left for what it holds; a taller cell, a shorter heading, or no heading; nothing will shrink")
        if tall:
            self.elements.append(Text("panel_heading", Rect(inner.left, inner.top, inner.width, tall),
                                      panel.heading, t.heading, head_ink, bold=True))
            if panel.rule:
                self.elements.append(Fill("rule", Rect(inner.left, inner.top + TEXT_INSET_Y + tall,
                                                       inner.width, s.hairline), head_ink))
        return inner.inset(top=head)

    def figure(self, rect: Rect, source: Path | str, aspect: float, *, caption: str = "", frame: Rect | None = None) -> Rect:
        """An image, kept at its own aspect ratio inside the area given.

        `frame` は、絵のために取ってある枠 (= `frames` の出力。書かなければ名の行を除いた `rect`)。絵を `rect` より狭い
        所に立たせる側 (= マスの絵) が、マスいっぱいの枠を言う。

        ⚠ **名は絵の下辺に付ける。**枠の下に固定していた間は、縦横比で縮んだぶんだけ
        絵と名が離れ、どの絵の名なのか読めなくなった。

        ⚠ **名のために取るのは、名が折れる行ぶんだけ。**枠の高さの 7 分の 1 を取って真ん中に
        置いていた間は、縦に長い枠ほど名が絵から離れて浮いた (= 段とマスで組んだ頁で焼いて出た)。

        ⚠ **絵に下限が在る** (= アイコンの一辺)。高さが足りずにそれより低くなる絵は置かずに止まる。

        ⚠ **名を取った残りが無ければ止まる。**残りを 1 EMU に切り上げて置いていた間は、高さ 0 の絵が
        書き出され、頁には名だけが残った (= 字を大きくして、絵の場所が名の高さを下回った頁で出た)。
        """
        t, p, s = self.theme.type, self.theme.palette, self.theme.spacing
        area, tall = rect, 0
        if caption:
            tall = self.theme.caption_height(caption, rect.width)
            if rect.height <= tall + s.gap_s:
                raise PageFullError(
                    f"a picture has {rect.height} EMU of height and its name alone takes {tall + s.gap_s} — "
                    "nothing is left for the picture; take something off the page, or drop the name")
            area, _rest = rect.split_top(rect.height - tall - s.gap_s)
        # ⚠ **高さで詰められた絵が、`figure_floor` (= 書かなければアイコンの一辺) より低くなるなら止まる。**縮むのは絵の性質だが、アイコンの
        # 一辺より低い絵は、もう図として読めない。横に長い絵が幅いっぱいで低いのは、詰められたのではない
        if area.height < s.figure_floor and area.width > area.height * aspect:
            raise PageFullError(
                f"a picture is left {area.height} EMU of height, less than the {s.figure_floor} a picture stands "
                "(= `figure_floor`) — "
                "too small to read as a picture; take something off the page, or split it in two")
        placed = area.fit(aspect)
        self.elements.append(Figure("figure", placed, Path(source), aspect, frame=area if frame is None else frame))
        self._figures += 1
        if caption:
            strip = Rect(rect.left, placed.bottom + s.gap_s, rect.width, tall)
            size, bold = self.theme.caption_face()
            self.elements.append(Text("caption", strip, caption, size, p.ink if bold else p.muted, bold=bold,
                                      align="center"))
        return placed

    def chart(self, chart: Chart) -> None:
        """A chart, already worked out (= `types/bodies/chart/` decides what is drawn and how).

        グラフは頁の図解に数える (= 数字を形で見せている)。
        """
        self.elements.append(chart)
        self._figures += 1

    def table(self, rect: Rect, rows: list[list[str]], *, header: bool = True,
              highlight: dict[tuple[int, int], str] | None = None, shares: Sequence[float] | None = None) -> Rect:
        """A small table of words, marks and shades: where it was laid (= `laid_table` says how, cell by cell)."""
        return self.laid_table(rect, rows, header=header, highlight=highlight, shares=shares).rect

    def laid_table(self, rect: Rect, rows: list[list[str]], *, header: bool = True,
                   highlight: dict[tuple[int, int], str] | None = None, shares: Sequence[float] | None = None,
                   held: Mapping[tuple[int, int], int] | None = None, centre_values: bool = False) -> LaidTable:
        """A small table, and where its cells stand and what ground each row has. Empty cells are refused: write a dash if there is no value.

        セルは言葉か、状態の印 (= `Mark`) か、地の濃さを言った言葉 (= `Shade`。値の大小を地の濃さで見せる) か、
        部品を持つ印 (= `Held`。部品は呼ぶ側が、返したセルの矩形の上に重ねる)。
        行は、列のセルの並びか、全部の列をまたぐ区切り (= `Band` 1 つの行。何を分けるかは `tone` が言う)。

        列の幅は字の量で決まる。`shares` を渡すと、その比で割る (= 別の表と列を揃える)。`held` は部品を持つ
        セルの部品の高さ (= (行, 列) は 0 から。セルの上下の余白を除く)。渡すと、表は行ごとの高さで書かれる。
        `centre_values` は、値の列 (= 見出しの列を除く列) の字を中央に寄せる (= グラフの棒を揃えた表)。

        ⚠ **表の高さは行数が決める。**渡した枠は上限であって指示ではなく、行が
        入り切らなければ PowerPoint は枠を下へ伸ばす (= 頁から溢れる)。ここで
        必要な高さを測り、入らない宣言をその場で拒む。
        """
        widths = self.theme.column_widths(rows, rect.width, shares)
        heights = self.theme.table_row_heights(rows, widths, held)
        needed = sum(heights)
        if needed > rect.height:
            raise ValueError(
                f"{len(rows)} rows need {needed} EMU but the area is {rect.height} — "
                "give the table more room, or fewer rows; it will not shrink"
            )
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                if str(cell).strip() == "" and not isinstance(cell, (Held, Blank, Merge)):
                    raise ValueError(
                        f"empty cell at row {r}, column {c} — write an explicit dash; "
                        "a blank reads as a value nobody managed to fill in"
                    )
        self._check_merges(rows, header, held or {})
        placed = Rect(rect.left, rect.top, rect.width, needed)
        marks = frozenset((r, c) for r, row in enumerate(rows) for c, cell in enumerate(row)
                          if isinstance(cell, Mark))
        blanks = frozenset((r, c) for r, row in enumerate(rows) for c, cell in enumerate(row)
                           if isinstance(cell, Blank))
        shades = {(r, c): cell.level for r, row in enumerate(rows) for c, cell in enumerate(row)
                  if isinstance(cell, Shade) and cell.level}
        if header and any(r == 0 for r, _c in shades):
            raise ValueError(
                "a heading cell is given a shade — the heading row stands on the accent already; "
                "a shade belongs to the cells under it")
        bands = {r: self._divider(row[0]) for r, row in enumerate(rows) if divides(row)}
        if header and 0 in bands:
            raise ValueError("the heading row of a table is cells in columns — a band divides the rows under it")
        self.elements.append(
            Table("table", placed, tuple(tuple(str(c) for c in row) for row in rows),
                  header, highlight or {}, tuple(widths), marks, shades, bands,
                  tuple(heights) if held else (), centre_values, blanks, merged_rows(rows))
        )
        return LaidTable(placed, tuple(widths), tuple(heights), self._row_grounds(rows, bands, header))

    @staticmethod
    def _check_merges(rows: list[list[str]], header: bool, held: Mapping[tuple[int, int], int]) -> None:
        """Stop a cell that merges into a cell it cannot join: the heading, a band, nothing, or a part."""
        first_body = 1 if header else 0
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                if not isinstance(cell, Merge):
                    continue
                where = f"merge at row {r}, column {c}"
                if r <= first_body:
                    raise ValueError(
                        f"{where}: there is no cell above it in the body — the heading row is not merged into, "
                        "so the first row under it holds its own words")
                if divides(rows[r - 1]):
                    raise ValueError(f"{where}: a band stands above it — a merge does not cross a band")
                if c >= len(rows[r - 1]):
                    raise ValueError(f"{where}: the row above has no cell in this column")
                # 続けて書いた結合は、先頭の結合の行で止まる (= 部品の真下の 1 行だけ見ればよい)
                if (r - 1, c) in held:
                    raise ValueError(f"{where}: the cell above holds a part — a cell of a part is not merged into")

    def _row_grounds(self, rows: list[list[str]], bands: dict[int, tuple[str, str]], header: bool) -> tuple[str, ...]:
        """The ground of every row, as the table is written (= the stripes skip the rows that divide it)."""
        grounds, above = [], 0
        for r in range(len(rows)):
            if r in bands:
                above += 1
                grounds.append(bands[r][0])
                continue
            grounds.append(self.theme.table_ground(bool(header and r == 0), r - above))
        return tuple(grounds)

    def _divider(self, band: Band) -> tuple[str, str]:
        """(the ground, the colour of the words) of a row that divides a table.

        `tone` を書かない区切りは、見出しと同じ灰の地に本文の色。書いた区切りは、箱と同じ語彙で色を言う ―
        `table_look = "accent"` の表では箱と同じく地を塗り (= 差し色は濃い地に読める字)、`"plain"` の表では
        枠を色で言うカードと同じく色を字が持つ (= 地はほぼ紙の色)。
        """
        t, p = self.theme.type, self.theme.palette
        if not band.tone:
            return p.wash, p.ink
        named = self.theme.ground_names()
        if band.tone not in TONES and band.tone not in named:
            grounds = f"; this project names {', '.join(named)} in [theme.grounds]" if named else ""
            raise ValueError(
                f"band {str(band)!r} has tone {band.tone!r} — a tone is one of the palette's roles: "
                f"{', '.join(TONES)}{grounds}")
        if self.theme.table_look == "plain":
            look, words = self.outlined_look(Style(tone=band.tone), t.body, True)
            return look.fill, words
        fill, words, _edge = self.ground(band.tone, t.body, True)
        return fill, words
