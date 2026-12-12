"""A page built top-down: the frame (title, bands, footer), the space still free, and the hand-over of what was placed.

頁の骨。置く物ごとの口は継ぐ `_Looks`・`_Holders`・`_Words`・`_Marks` が持つ。
"""

from __future__ import annotations

from ...geometry import Rect
from ...tokens import DEFAULT, Theme, divides
from ..elements import Bar, Element, Fill, Lead, Text
from ._kinds import PageFullError
from ._looks import _Looks
from ._holders import _Holders
from ._words import _Words
from ._marks import _Marks


class Page(_Marks, _Words, _Holders, _Looks):
    """Build a page top-down. `body` is whatever space is still free."""

    def __init__(self, title: str, theme: Theme = DEFAULT, *, kicker: str = "",
                 condition: str = "", conclusion: str = "", footer: str = "",
                 sticker: str = "", needs_figure: bool = True) -> None:
        """Declare the whole frame at once: title, the bands, the footer.

        ⚠ **帯と出所はここで全部取る。** 後から下の帯を足せる形にしていた間は、
        先に受け取った `body` と重なった (= 実際に結論の帯が表の上に乗った)。
        `body` は残り全部で、それ以上は誰も削れない。
        """
        self.theme = theme
        self.elements: list[Element] = []
        self._remaining = theme.frame()
        self._figures = 0
        # 図解を持たなくてよいのは目次だけ。決めるのは型で、宣言の側からは触れない ―
        # 本文の頁がここを外せるなら、箱の中の文字だけの頁が戻ってくる。
        self._needs_figure = needs_figure
        self._title_bar(title, kicker, sticker)
        if condition:
            self._band(condition, conclusion=False)
        if footer:
            self._footer(footer)
        if conclusion:
            self._band(conclusion, conclusion=True)
        self._frozen = True

    # -- structure -----------------------------------------------------------

    @property
    def body(self) -> Rect:
        """The space not yet spoken for."""
        return self._remaining

    def _take_top(self, height: int, gap: int | None = None) -> Rect:
        """Take a band of that height off the top of what is left, and `gap` under it (= `band_gap` unless said)."""
        if getattr(self, "_frozen", False):
            raise RuntimeError("the frame is settled; everything else divides `body`")
        if height > self._remaining.height:
            raise PageFullError(
                f"asked for {height} EMU of height, {self._remaining.height} left — "
                "a page that does not fit is a page that needs splitting, not shrinking"
            )
        band, rest = self._remaining.rows([height, max(self._remaining.height - height, 1)])
        gap = self.theme.spacing.band_gap if gap is None else gap
        self._remaining = Rect(rest.left, band.bottom + gap, rest.width, self._remaining.bottom - band.bottom - gap)
        return band

    def _take_at(self, top: int, height: int, gap: int) -> Rect:
        """Take a band of that height starting at that height of the slide (= the title, where the layout puts it), and `gap` under it."""
        if getattr(self, "_frozen", False):
            raise RuntimeError("the frame is settled; everything else divides `body`")
        rest = self._remaining
        if top + height + gap >= rest.bottom:
            raise PageFullError(
                f"the title band ends at {top + height} EMU, and the page ends at {rest.bottom} — "
                "a page that does not fit is a page that needs splitting, not shrinking")
        band = Rect(rest.left, top, rest.width, height)
        self._remaining = Rect(rest.left, band.bottom + gap, rest.width, rest.bottom - band.bottom - gap)
        return band

    def _take_bottom(self, height: int) -> Rect:
        if getattr(self, "_frozen", False):
            raise RuntimeError("the frame is settled; everything else divides `body`")
        if height > self._remaining.height:
            raise PageFullError(f"asked for {height} EMU of height, {self._remaining.height} left")
        top = Rect(self._remaining.left, self._remaining.top, self._remaining.width,
                   self._remaining.height - height - self.theme.spacing.band_gap)
        strip = Rect(self._remaining.left, self._remaining.bottom - height, self._remaining.width, height)
        self._remaining = top
        return strip

    # -- the things a page may contain ---------------------------------------

    def _title_bar(self, title: str, kicker: str, sticker: str = "") -> None:
        """The title, the small words above it, the sticker beside it, and the line under them.

        ⚠ **題の帯は、題が折れる行ぶんの高さを取る。**1 行ぶんで固定していた間は、2 行に折れた題が
        帯から下へはみ出し、本体の最初の物に重なった (= 枠どうしは離れているので、検査は掴まない)。
        1 行の題の帯は今までの高さのままで、折れた行ごとに 1 行ぶん伸びる。題の上の小さい字は
        伸びない (= 伸びたぶんは全部題のもの)。

        ⚠ **題の上の小さい字の段は、その字の大きさで決まる** (= `kicker_height`)。帯を題と 1:2 に
        割っていた間は、小さい字だけを大きくした案件で、小さい字が題の頭に乗った。

        ⚠ **字と札は、レイアウトが印字する物の手前で止まる** (= `Theme.title_band`)。帯を頁の幅いっぱいに
        使っていた間は、右上にロゴの在るテンプレートで、長い題と札がロゴに乗った。

        ⚠ **題の上の小さい字は、資料によっては題の左に同じ行で置く** (= `[theme] kicker = "beside"`。
        差し色の太字で、題の 1 行目に)。帯の高さは上に置く時と同じで、題はそのぶん狭い幅で折れる。
        **題の枠の中に、題と同じ段落の頭の字として置く** (= `Lead`)。別の枠に置いて縦の中央を揃えていた間は、
        小さい字を題より小さくすると、字の下の線が題の下の線より上に浮いた。

        ⚠ **折れた題が、レイアウトが頁を横切って描く線に乗るなら止まる。**横切る物は幅を詰めても
        避けられず、題の帯が伸びても動かない (= 2 行目が題の下の罫線に乗った。映す資料で出た)。

        ⚠ **題の帯の下にレイアウトの罫線が残る頁は、その下から続ける** (= `Theme.under_the_title`)。字の小さい
        使い方の頁は帯が低く、本文が罫線より上から始まって箱が罫線に乗った。その頁では題の下の線を自分では
        引かない (= 線はレイアウトのもの 1 本)。

        札は題の帯の右端に、題の字の枠の真ん中の高さで置く (= 題は枠の真ん中に寄るので、何行に折れても
        札と題が揃う)。**題の字の枠は、札と、札との間の空きのぶん狭い** (= 題が札の下へ回り込まない。
        行もその幅で数える)。
        """
        t, s, p = self.theme.type, self.theme.spacing, self.theme.palette
        tag = self.theme.sticker_width(sticker) if sticker else 0
        lines, left, right = self.theme.title_band(title, sticker, kicker)
        lead = self.theme.kicker_lead(kicker)
        longest = self.theme.unbreakable(title, t.title, bold=True)
        if lead and right - left - lead - 2 * s.text_inset < longest:
            raise PageFullError(
                f"the kicker {kicker!r} leaves the title no room beside it for its longest word — "
                "beside a title it is a number and a word or two, not a sentence")
        if tag and right - left - lead - tag - s.gap_m - 2 * s.text_inset < longest:
            raise PageFullError(
                f"the sticker {sticker!r} leaves the title no room for its longest word — "
                "a sticker is a word or two (= draft, illustrative), not a sentence")
        folded = (lines - 1) * self.theme.line_height(t.title)
        if self.theme.under.title and self.theme.under.title_frame is not None:
            # レイアウトの題の枠の高さに置く (= 複製した頁の題と同じ高さ)。上に置く小さい字は、その枠の上に
            top, height = self.theme.title_row()
            above = s.kicker_height if kicker and not lead else 0
            bar = self._take_at(max(top - above, self.theme.slide.top), height + above + folded, s.title_gap)
        else:
            bar = self._take_top(s.title_height + folded, s.title_gap)
        # 字と札が使うのは、レイアウトが印字する物 (= ロゴ) の手前まで。帯そのものは頁の幅のまま
        clear = Rect(left, bar.top, right - left, bar.height)
        if kicker and not lead:
            kick, main = clear.split_top(s.kicker_height)
            self.elements.append(Text("kicker", kick, kicker, self.theme.kicker_size, p.muted))
        else:
            main = clear
        # 題の 1 行目の頭 (= 題は枠の真ん中に寄るので、折れた行ぶんの高さを引いて半分)
        row = self.theme.line_height(t.title)
        first = main.top + max((main.height - lines * row) // 2, 0)
        # ⚠ **レイアウトの線が題の 1 行目の字を横切るなら止まる** (= 取り消し線に見える)。題の帯を題の枠に
        # 合わせても残るのは、題の枠そのものを線が横切る雛形か、題の枠を持たないレイアウト。直せるのは、
        # 型の頁を乗せるレイアウトの方
        # 字の高さ (= 行の高さから行間を除いた、字が実際に立つ所)。線が行間だけを通るなら取り消し線にはならない
        size = self.theme.pt(t.title)
        glyph = max((row - size) // 2, 0)
        struck = self.theme.crossing_line(Rect(main.left, first + glyph, main.width, size))
        if struck is not None:
            name, line = struck
            raise PageFullError(
                f"the layout draws {repr(name) if name else 'a line'} at {(line.top + line.height // 2) / 914400:.2f} in "
                "from the top, through the title — it would read struck through. Put the declared pages on the "
                "layout of a specimen page whose title sits clear of it (`[theme] layout_of_page`)")
        if lines > 1:
            # ⚠ **折れて増えた行が、レイアウトが頁を横切って描く物 (= 題の下の罫線) に掛かるなら止まる。**
            # 帯は下へ伸びるが、レイアウトの線は動かない。幅を詰めても避けられないので、直せるのは題の長さだけ。
            # 1 行の題は止めない (= 題を短くしても直らない頁を、ここで止めない)
            if self.theme.crossed(Rect(main.left, first + row, main.width, (lines - 1) * row)):
                raise PageFullError(
                    f"the title folds to {lines} lines, and the lines it folds onto land on a line the "
                    "layout draws across the page — say it shorter, so it stays on one line")
        words = Rect(main.left, main.top, main.width - (tag + s.gap_m if tag else 0), main.height)
        beside = Lead(kicker, self.theme.kicker_size, p.accent, lead) if lead else None
        self.elements.append(Text("title", words, title, t.title, p.ink, bold=True, lead=beside))
        lower = self.theme.under_the_title(bar) - self._remaining.top
        if lower > 0:
            # レイアウトの罫線が、残りの始まる所より下に在る頁: 残りはその線の下から。題の下の線は自分では引かない
            if lower >= self._remaining.height:
                raise PageFullError("a line the layout draws across the page leaves no room under the title")
            self._remaining = self._remaining.inset(top=lower)
        else:
            # 題の字の下から帯の足元のすぐ下までに、レイアウトが頁を横切る線を引いていれば、それが題の下の線
            # (= 道具の線を重ねると 2 本になる)
            foot = first + (lines - 1) * row + glyph + size
            if self.theme.crossing_line(Rect(bar.left, foot, bar.width, bar.bottom + s.gap_m - foot)) is None:
                line = Rect(bar.left, bar.bottom, bar.width, s.hairline)
                start, end = self.theme.clear(line)
                self.elements.append(Fill("rule", Rect(start, line.top, end - start, line.height), p.rule))
        if tag:
            # 灰の細枠に灰の字 (= 頁の中身より一段うしろに引いた見た目)。地は塗らない
            tall = self.theme.line_height(t.body) + 2 * s.bar_pad_y
            self.elements.append(Bar(
                "sticker", Rect(main.right - tag, main.top + max((main.height - tall) // 2, 0), tag, tall),
                sticker, t.body, p.muted, outline=p.muted))

    def _band(self, text: str, *, conclusion: bool = False) -> None:
        """A declared condition (top) or the reading to take away (bottom).

        `band_look = "outlined"` の帯は枠と色を持つ。上 (= 条件) は紙の地 (= `[theme] band_wash` を書けば、差し色を
        その割合だけ混ぜた地) に差し色の枠と太字、
        下 (= 結論) は灰のごく薄い地に灰の枠と本文の色の太字 ― 上は頁が前提にする読み、下は読み手に
        持ち帰らせる言葉で、下は本文の大きさ (= 上より一段小さい)。

        ⚠ **帯は、文が折れる行ぶんの高さを取る** (= 題の帯と同じ)。1 行ぶんで固定していた間は、2 行に折れた
        文の 2 行目が帯の枠の下へはみ出して描かれ、枠どうしは重ならないので検査も掴まなかった。1 行の帯は
        今までの高さのままで、折れた行ごとに 1 行ぶん伸びる。
        """
        p, t, s = self.theme.palette, self.theme.type, self.theme.spacing
        outlined = self.theme.band_look == "outlined"
        size = t.body if outlined and conclusion else t.band
        bold = outlined or conclusion
        # 字が使える幅 (= 帯の内側の余白と、文字の枠の左右の余白を除く)
        room = self._remaining.width - 2 * s.pad - 2 * s.text_inset
        folded = (self.theme.wraps(text, room, size, bold=bold) - 1) * self.theme.line_height(size)
        rect = (self._take_bottom(s.conclusion_height + folded) if conclusion
                else self._take_top(s.band_height + folded))
        if outlined:
            hue = p.muted if conclusion else p.accent
            ground = p.thinned(p.BAND_WASH, hue) if conclusion else p.thinned(self.theme.band_wash, hue)
            self.elements.append(Fill("band", rect, ground, outline=hue, rounded=True))
            self.elements.append(Text("band_text", rect.inset(s.pad), text, size,
                                      p.ink if conclusion else hue, bold=bold))
            return
        self.elements.append(Fill("band", rect, p.rule if conclusion else p.band))
        self.elements.append(
            Text("band_text", rect.inset(s.pad), text, size, p.ink, bold=bold)
        )


    def _footer(self, text: str) -> None:
        """Where the numbers came from."""
        t, p, s = self.theme.type, self.theme.palette, self.theme.spacing
        rect = self._take_bottom(s.footer_height)
        self.elements.append(Text("footer", rect, text, t.caption, p.muted))

    # -- finishing -----------------------------------------------------------

    def build(self) -> list[Element]:
        """Hand over the placed elements, refusing a page with nothing to look at."""
        if self._needs_figure and self._figures == 0:
            raise ValueError(
                "this page has no figure — only a chart, a picture, or a shape that shows how things relate "
                "(a timeline's bars, overlapping circles, boxes joined by three arrows or more across rows "
                "and columns) counts; words in boxes, cards, tables and boxes in a single row or column "
                "joined by arrows do not, so set them beside a picture or a chart "
                "(a `figure` or `chart` page with the cards or table added, or a `compose` cell for the picture "
                "or chart next to them); when the person who asked for the page said no figure is wanted, "
                'write their words as `no_figure = "…"`'
            )
        return list(self.elements)
