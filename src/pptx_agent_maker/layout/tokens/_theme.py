"""Everything a page may know about how the deck looks (`Theme`, `DEFAULT`). Read by every page builder."""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Mapping, Sequence

from pptx_agent_maker.layout.geometry import Rect, pt
from pptx_agent_maker.layout.tokens._error import ThemeError
from pptx_agent_maker.layout.tokens._fonts import advance
from pptx_agent_maker.layout.tokens._palette import Palette
from pptx_agent_maker.layout.tokens._spacing import Spacing, Under, _furniture, divides, merged_rows, table_column_count
from pptx_agent_maker.layout.tokens._type import LEADING, Type, USES


SLIDE_16_9 = Rect(0, 0, 12192000, 6858000)


@dataclass(frozen=True)
class Theme:
    """Everything a page is allowed to know about how the deck looks."""

    slide: Rect = SLIDE_16_9
    type: Type = field(default_factory=Type)
    palette: Palette = field(default_factory=Palette)
    spacing: Spacing = field(default_factory=Spacing)
    #: 案件が意味の名前を付けた地 (= `[theme.grounds]`)。並びは宣言の順で、凡例もこの順に並ぶ
    grounds: tuple[tuple[str, str], ...] = ()
    #: 型の頁が乗るレイアウトが持つ物 (= 見本から読む。案件の `[theme]` からは書けない)
    under: Under = field(default_factory=Under)
    #: 題の上の小さい字の置き場 (= `KICKERS`。案件が `[theme] kicker` で決める)
    kicker: str = "above"
    #: 本体の箱の高さ (= `BOX_HEIGHTS`)、カードの見た目 (= `CARD_LOOKS`)、帯の見た目 (= `BAND_LOOKS`)。
    #: どれも既定は今までの見た目で、案件が `[theme]` で選ぶ
    box_height: str = "text"
    card_look: str = "filled"
    band_look: str = "plain"
    #: `band_look = "outlined"` の条件の帯の地に混ぜる差し色の割合 (= `BAND_WASHES`。0 は紙)
    band_wash: float = 0.0
    #: 表のセルの地の段の作り方 (= `SHADE_LOOKS`)。`Palette.shade` が読む
    shade_look: str = "accent"
    #: 案件が書いた太枠の太さ (pt、= `STRONG_LINES`)。書かなければ None で、道具の既定 (= `Spacing.strong_line`)
    strong_line_set: float | None = None
    #: 線表の棒の見た目 (= `BAR_LOOKS`)
    bar_look: str = "filled"
    #: 内容未定の物の見た目 (= `TENTATIVE_LOOKS`)
    tentative_look: str = "muted"
    #: 絵の下の名の見た目 (= `CAPTION_LOOKS`)
    caption_look: str = "plain"
    #: 表の見た目 (= `TABLE_LOOKS`)。これも既定は今までの見た目
    table_look: str = "accent"
    #: この見た目の使い方の名前 (= 道具の `read` / `present` か、案件が `[theme.uses]` で名付けたもの)
    use: str = "read"
    #: この案件が知っている使い方と、それぞれの字の大きさ (= 資料と頁が `use` で名指す先。`using`)
    scales: tuple[tuple[str, Type], ...] = tuple(USES.items())

    def using(self, use: str | None) -> "Theme":
        """This look in the sizes of another use the project knows (= what a deck or a page names with `use`).

        変わるのは字の大きさと、それに付いて行く帯の高さ、使い方が選んだ箱の高さ (= `box_height`) と表の
        見た目 (= `table_look`) だけ。書体・色・余白・下敷きは同じ資料のまま。

        ⚠ **選べるのは使い方の名前だけ** (= 大きさを 1 つずつは書けない)。役ごとの大きさが頁に書けると、同じ
        役の字が頁によって違う大きさになる。名前で選ぶなら、同じ使い方の頁どうしは必ず揃う。
        """
        if use is None or use == self.use:
            return self
        known = dict(self.scales)
        if not isinstance(use, str) or use not in known:
            raise ThemeError(
                f"`use` is {use!r} — this project knows {', '.join(repr(name) for name in known)} "
                "(= the toolkit's own, and the ones named under [theme.uses])")
        type = replace(known[use], family=self.type.family)
        box_height = type.box_height_set or self.box_height
        table_look = type.table_look_set or self.table_look
        return replace(self, use=use, type=type, spacing=_furniture(type, self.kicker), box_height=box_height,
                       table_look=table_look)

    def caption_face(self) -> tuple[float, bool]:
        """The size and the weight of a picture's name (= `caption_look`)."""
        return (self.type.stage, True) if self.caption_look == "label" else (self.type.caption, False)

    def caption_height(self, caption: str, width: int) -> int:
        """How tall a picture's name runs under a picture that wide (= its words have the width less the text box's own)."""
        size, bold = self.caption_face()
        return self.wrapped_height(caption, max(width - 2 * self.spacing.text_inset, 1), size, bold=bold)

    def ground_names(self) -> tuple[str, ...]:
        return tuple(name for name, _colour in self.grounds)

    def frame(self) -> Rect:
        """The slide minus its margins — where every page starts.

        下の余白は、頁の足元 (= `foot`) から取る。レイアウトが頁の下に何も印字しなければ、頁の下端から。
        """
        s = self.spacing
        return self.slide.inset(left=s.margin_x, right=s.margin_x,
                                top=s.margin_top, bottom=self.slide.bottom - self.foot() + s.margin_bottom)

    def foot(self) -> int:
        """Where the page ends for what is placed on it: the top of what the layout prints across its lower half.

        ふつうは頁の下端。頁の下半分に、レイアウトが頁を横切って印字する物 (= 頁番号と注記の上に引いた線、
        足元の帯) が在れば、そのうちいちばん上の物の上端 ― そこから下はレイアウトの物で、本文から見れば頁の縁。

        ⚠ **頁の下端から余白を取っていた間は、レイアウトの線を見ていなかった。**線が頁の下端から 0.9cm より
        下に在るテンプレートで、本文の下端 (= 目次のカードの列、出所の帯) が線の 0.2cm 手前まで下り、
        テンプレートから複製した頁が線の手前に残す余白が無かった (= 重なってはいないので、検査は言わない)。
        線がそれより上に在れば、本文は線を越えて下まで続いていた (= 検査は細い線を数えない)。

        頁の上半分から始まる物 (= 頁を丸ごと覆う地、題の下の罫線) と、頁の片側に在る物 (= 隅のロゴ) は数えない。
        """
        middle = self.slide.left + self.slide.width // 2
        half = self.slide.top + self.slide.height // 2
        return min((thing.top for thing in self.under.prints
                    if thing.left < middle < thing.right and half <= thing.top < self.slide.bottom),
                   default=self.slide.bottom)

    @property
    def strong_line(self) -> int:
        """How thick the line of a strong box is, in EMU: as the project wrote it (= `[theme] strong_line`), else the tool's."""
        return self.spacing.strong_line if self.strong_line_set is None else pt(self.strong_line_set)

    def line_height(self, size: float | None = None) -> int:
        """One line of type, including its leading."""
        return round(pt(self.type.body if size is None else size) * (self.type.leading_set or LEADING))

    def lines(self, text: str, width: int, size: float | None = None) -> int:
        """How many lines this text takes at that width.

        ⚠ **全角 1 文字ぶんの幅で数える** ― 日本語の頁なので、これが実寸に近く、
        英数字まじりでは多めに出る (= 余らせるほうへ外す)。折り返しを勘定せずに
        枠を割ると、見出しが本文に重なり、表の下の読み方が表の中へ入る
        (= どちらも実際に焼いて初めて出た)。
        """
        size = self.type.body if size is None else size
        per_line = max(int(width / pt(size)), 1)
        return max(sum(-(-len(line) // per_line) for line in str(text).split("\n")), 1)

    def text_height(self, text: str, width: int, size: float | None = None) -> int:
        """The height that text actually needs at that width."""
        return self.lines(text, width, size) * self.line_height(size)

    def width(self, text: str, size: float | None = None, *, bold: bool = False, family: str = "") -> int:
        """How wide this text runs on one line.

        `lines` は全角 1 文字ぶんで数えて余らせるが、**1 行に収まるかどうか**を決める場面では
        それだと欧文が倍に出て、収まる文字まで外へ追い出す。ここは字ごとの幅で数える
        (= `advance`)。半角を一律 0.6 文字ぶんで数えた間は、`m` を含む 4 文字の名前が枠から
        溢れて折れた (= 焼いて初めて出た)。
        """
        size = self.type.body if size is None else size
        family = family or self.type.family
        return round(max(sum(advance(c, bold, family) for c in line)
                         for line in str(text).split("\n")) * pt(size))

    def table_row_height(self) -> int:
        """One row: the line box plus the cell padding. Nothing renders shorter."""
        return self.line_height() + 2 * self.spacing.cell_pad_y

    def table_height(self, rows, widths: list[int] | None = None,
                     held: Mapping[tuple[int, int], int] | None = None) -> int:
        """What a table will actually occupy.

        行数だけを渡すと 1 行 1 段として数える。中身と列幅を渡すと**折り返しを
        勘定する** ― 長いラベルの列は 2 段にも 3 段にもなる。行ごとの数え方は `table_row_heights`。
        """
        if isinstance(rows, int):
            return rows * self.table_row_height()
        if widths is None:
            return len(rows) * self.table_row_height()
        return sum(self.table_row_heights(rows, widths, held))

    def table_row_heights(self, rows, widths: Sequence[int],
                          held: Mapping[tuple[int, int], int] | None = None) -> list[int]:
        """How tall each row of a table is at these column widths: its words as they wrap, or the part a cell holds.

        `held` は部品を持つセル (= (行, 列) は 0 から) と、その部品の高さ (= セルの上下の余白を除く)。行の高さは、
        その行の字の段数と、部品の高さの大きい方に、上下の余白を足した物。

        ⚠ **折り返しは描かれる幅で数える** (= `wraps`)。全角 1 字ぶんで数える `lines` では、1 行に収まる
        全角の名前の列が 2 段と数えられ、入る表が「入らない」で止まった。見出しの行と区切りの行は太字で数える。
        """
        held = held or {}
        spans = merged_rows(rows)
        heights = []
        for index, row in enumerate(rows):
            tallest = self.line_height()
            bold = index == 0 or divides(row)
            # 区切りの行は全部の列をまたぐ (= 1 列の幅で折ると、長い区切りが何段にも数えられる)
            for column, (cell, width) in enumerate(zip(row, [sum(widths)] if divides(row) else widths)):
                if (index, column) in spans:
                    continue
                tallest = max(tallest, held.get((index, column), self._words_height(cell, width, bold)))
            heights.append(tallest + 2 * self.spacing.cell_pad_y)
        # 結合したマスの字は、結合した行の高さの合計に収まればよい (= 先頭の行だけを伸ばさない)。足りない分は最後の行が持つ
        for (index, column), count in spans.items():
            short = (self._words_height(rows[index][column], widths[column], False) + 2 * self.spacing.cell_pad_y
                     - sum(heights[index:index + count]))
            if short > 0:
                heights[index + count - 1] += short
        return heights

    def _words_height(self, cell, width: int, bold: bool) -> int:
        """How tall a cell's words stand as they wrap in a column `width` wide, the padding left out."""
        usable = width - 2 * self.spacing.cell_pad_x
        return self.wraps(str(cell), max(usable, 1), bold=bold) * self.line_height()

    def table_ground(self, heading: bool, row: int) -> str:
        """The ground of a table's row: the heading's, or the body's stripe (= `row` from 0 at the top, bands not counted).

        見出しは差し色、本文は 1 行おきに薄く敷く (= 横に目が滑らないように)。`table_look = "plain"` の表は、
        見出しを灰の地に、本文は縞なしの紙の色にする (= 目を滑らせるのは罫線)。書き出しと、セルの部品の字の色
        (= その地の上で読める色) が同じ物を読む。区切りの行と地の濃さを言ったセルは、自分の地を持つ。
        """
        if self.table_look == "plain":
            return self.palette.wash if heading else self.palette.paper
        if heading:
            return self.palette.accent
        return self.palette.band if row % 2 == 0 else self.palette.paper

    def column_widths(self, rows, total: int, shares: Sequence[float] | None = None) -> list[int]:
        """Share the width out by how much each column has to say, or by the shares the page wrote (= `table_columns`).

        書いた比があれば、字の量は見ない (= 比のとおりに割る。別の表と列を揃えるための口なので、中身が変わっても
        幅は変わらない)。1 つの表を区切りごとに 2 つに割ると、幅が表ごとに字の量から決まってずれる。

        均等に割ると、長いラベルの列だけが折り返して表が縦に伸び、下に置いたはずの
        読み方を飲み込む。列ごとに、いちばん長いセルが 1 行で要る幅 (= 描かれる幅と、セルの左右の余白) を
        測る。全部の列が折れずに入るなら、まずその幅を配り、余りを同じ比で足す。入らない時は、どの列にも
        下限を置いて、残りをその比で分ける。

        ⚠ **要る幅は字の数でなく描かれる幅で測る** (= `width`)。字の数の比で配った間は、全角の名前の列が
        数字の列と同じ割合でしか広がらず、折れて表が倍の高さに数えられた。見出しの行は太字で測る。
        """
        if shares is not None:
            return self.shared_widths(shares, total)
        heading = rows[0] if rows and not divides(rows[0]) else None
        rows = [row for row in rows if not divides(row)] or rows        # 区切りの行は列の幅を決めない
        columns = table_column_count(rows)
        pad = 2 * self.spacing.cell_pad_x
        want = [max((self.width(str(row[i]), bold=row is heading) if i < len(row) else 0) for row in rows) + pad
                for i in range(columns)]
        scale = sum(want)
        if scale <= total:
            widths = [w + round((total - scale) * w / scale) for w in want]
        else:
            floor = total // (columns * 3)
            room = total - floor * columns
            widths = [floor + round(room * w / scale) for w in want]
        widths[-1] = total - sum(widths[:-1])
        return widths

    @staticmethod
    def even_values(widths: Sequence[int]) -> list[int]:
        """The same widths with the value columns (= all but the first, the heading column) shared alike.

        表の列にグラフの棒を揃える時 (= `align_to`)、値の列の中心が等しい間隔で並ぶようにする。見出しの列はそのまま。
        割り切れない分は最後の列が取る (= 幅の合計は変わらない)。
        """
        first, values = widths[0], len(widths) - 1
        if values < 1:
            return list(widths)
        each = (sum(widths) - first) // values
        return [first, *[each] * (values - 1), sum(widths) - first - each * (values - 1)]

    @staticmethod
    def shared_widths(shares: Sequence[float], total: int) -> list[int]:
        """`total` divided in the ratio of `shares`; the last column takes what rounding leaves (= the widths add up to `total`)."""
        whole = sum(shares)
        widths = [round(total * share / whole) for share in shares[:-1]]
        return widths + [total - sum(widths)]

    def wraps(self, text: str, width: int, size: float | None = None, *, bold: bool = False) -> int:
        """How many lines this text takes at that width, broken the way a text box breaks it.

        `lines` は全角 1 文字ぶんで数えて余らせる。地の文にはそれでよいが、**枠の高さを
        その字数で決める場所**では余りがそのまま空白になる ― 英数字と記号の短い見出しが
        2 行と数えられ、箱の中に 1 行ぶんの空きが残った。ここは語の切れ目で折る
        (= 空白で区切られた語は割らない、全角は 1 文字ごとに折れる)。幅は `width` と同じ数え方。

        ⚠ `width` は**文字が使える幅**で渡す (= 文字の枠は左右に `text_inset` を取る)。
        """
        size = self.type.body if size is None else size
        em, family = pt(size), self.type.family
        total = 0
        for paragraph in str(text).split("\n"):
            lines, used = 1, 0.0
            for space, word in re.findall(r"(\s*)([^\s\u2E80-\uFFFF]+|[\u2E80-\uFFFF])", paragraph):
                wide = sum(advance(c, bold, family) for c in word) * em
                lead = sum(advance(c, bold, family) for c in space) * em
                if used and used + lead + wide > width:
                    lines, used, lead = lines + 1, 0.0, 0.0
                if wide > width:                       # 1 語が 1 行より長い: 文字の途中で折れる
                    lines += int((used + wide) // width)
                    used = (used + wide) % width
                else:
                    used += lead + wide
            total += lines
        return max(total, 1)

    def unbreakable(self, text: str, size: float | None = None, *, bold: bool = False) -> int:
        """The width of the longest run that cannot be broken (= a word; a full-width character)."""
        size = self.type.body if size is None else size
        family = self.type.family
        runs = re.findall(r"[^\s\u2E80-\uFFFF]+|[\u2E80-\uFFFF]", str(text)) or [""]
        return round(max(sum(advance(c, bold, family) for c in run) for run in runs) * pt(size))

    def wrapped_height(self, text: str, width: int, size: float | None = None, *,
                       bold: bool = False) -> int:
        """The height that text needs at that width, by `wraps`."""
        return self.wraps(text, width, size, bold=bold) * self.line_height(size)

    def sticker_width(self, sticker: str) -> int:
        """How wide a page's sticker stands: its words on one line, with room at each side."""
        return self.width(sticker, self.type.body) + 2 * self.spacing.pad

    def clear(self, band: Rect) -> tuple[int, int]:
        """(left, right) of the stretch of a band that stays off what the layout prints there.

        帯に縦で掛かる物のうち、帯の右半分に在る物は右端を、左半分に在る物は左端を、その手前まで
        詰める。真ん中をまたぐ物 (= 頁を横切る飾り) は幅では避けられないので、そのまま ― 重なりの検査が
        言う。
        """
        left, right, gap = band.left, band.right, self.spacing.gap_s
        middle = band.left + band.width // 2
        for thing in self.under.prints:
            if (thing.bottom <= band.top or band.bottom <= thing.top
                    or thing.right <= band.left or band.right <= thing.left):
                continue
            if thing.left >= middle:
                right = min(right, thing.left - gap)
            elif thing.right <= middle:
                left = max(left, thing.right + gap)
        return left, right

    @property
    def kicker_size(self) -> float:
        """The size of the small words of a title: as the project wrote it, else as where they stand says.

        書かなければ、上に置く時は出所の字、題の左に置く時は題の字 (= 今までの見た目)。
        """
        if self.type.kicker_set is None and self.kicker == "beside":
            return self.type.title
        return self.type.kicker

    def kicker_lead(self, kicker: str) -> int:
        """How much of the title's line the small words take when they stand beside it (= none above it).

        字の幅と、題との間の空き (= 文字の枠の左右の余白 1 つぶん)。書き出しは、この幅を題の段落のぶら下げの
        字下げに書く (= 題の 1 行目はこの位置から、折れた行もこの位置に揃う)。
        """
        if not kicker or self.kicker != "beside":
            return 0
        return self.spacing.text_inset + self.width(kicker, self.kicker_size, bold=True)

    def crossed(self, band: Rect) -> bool:
        """Whether the layout prints something across the middle of a band (= what `clear` cannot keep off).

        幅を詰めて避けられるのは、片側に在る物だけ。頁を横切る物 (= 罫線) に掛かるかどうかは、
        ここが言う。
        """
        middle = band.left + band.width // 2
        return any(thing.top < band.bottom and band.top < thing.bottom and thing.left < middle < thing.right
                   for thing in self.under.prints)

    def crossing_line(self, row: Rect) -> tuple[str, Rect] | None:
        """The first line the layout draws across the middle of a row of type (= its name and where it is), if any.

        ⚠ **数えるのは線だけ。**題の後ろに敷く地 (= 帯の色の矩形や絵) は題がその上に乗るように描かれていて、
        字を横切っても題は読める。線が字の真ん中を通ると、取り消し線に見える。
        """
        middle = row.left + row.width // 2
        return next(((name, line) for name, line in self.under.lines
                     if line.top < row.bottom and row.top < line.bottom and line.left < middle < line.right), None)

    def title_row(self) -> tuple[int, int]:
        """(top, height) of a page's title band while its title stays on one line.

        ふつうは、頁の内側の枠の上端から、決まった高さ (= 今までと同じ)。レイアウトに題の枠が在る時は、
        その枠の上端から、その枠の高さ ― 型の頁の題が、複製した頁の題と同じ高さに出る。ただし枠の中を
        頁を横切って通る線 (= 題の下の罫線) が在れば、帯はその線の手前で止まる (= 線は題の下に来る)。
        高さは、題の 1 行より低くはしない。
        """
        frame, s = self.frame(), self.spacing
        seat = self.under.title_frame if self.under.title else None
        if seat is None:
            return frame.top, s.title_height
        bottom, middle = seat.bottom, seat.left + seat.width // 2
        for _name, line in self.under.lines:
            if line.left < middle < line.right and seat.top < line.top < bottom:
                bottom = line.top
        return seat.top, max(bottom - seat.top, self.line_height(self.type.title))

    def under_the_title(self, band: Rect) -> int:
        """Where the page may go on under its title band: under what the layout prints across the page there.

        ふつうは、帯の下端から題の下の間 (= `title_gap`) を空けた所。題の帯の下端より下、頁の上半分のうちに、
        レイアウトが頁を横切って印字する物 (= 題の下の罫線) が在れば、そのいちばん下から同じ間を空けた所。

        ⚠ **題の下の間は、題の下の線から数える。**道具が自分で線を引く頁は、線が帯の下端に在るので、線から
        数えたのと同じ。レイアウトの線が題の枠のすぐ下に在る頁で、題の枠から数えていた間は、線から本体までが
        頁のほかの間より狭く見えた (= 線の太さと、枠から線までのぶん)。

        ⚠ **題の帯の高さは使い方で変わるが、レイアウトの線は動かない。**字の小さい使い方の頁 (= 紙 1 枚の頁) は
        帯が低く、本文がテンプレートの罫線より上から始まって、箱が罫線に乗った (= 検査は細い線を数えない)。

        頁の下半分に届く物 (= 出所の上の罫線、頁を丸ごと覆う地) は数えない ― その下から始めたら本文が無い
        (= 出所の上の罫線は、本文の終わる所を決める。`foot`)。
        """
        middle = band.left + band.width // 2
        half = self.slide.top + self.slide.height // 2
        lowest = max((thing.bottom for thing in self.under.prints
                      if thing.left < middle < thing.right and band.bottom < thing.bottom <= half),
                     default=None)
        return (band.bottom if lowest is None else lowest) + self.spacing.title_gap

    def title_band(self, title: str, sticker: str = "", kicker: str = "") -> tuple[int, int, int]:
        """(lines, left, right) of a page's title band: how far the title folds, and where it may run.

        ⚠ **題の行を数えるのはここ 1 か所。**頁は題の帯の高さをこの数から取り、検査 (= `long_title`)
        は同じ数で 3 行以上を知らせる。別々に数えると、帯が 2 行ぶん取ったのに検査は 3 行と言う。
        札を持つ頁は、札と、札との間の空きのぶんだけ題が狭い。題の上の小さい字を題の左に置く資料
        (= `kicker = "beside"`) では、その字のぶんも狭い。

        ⚠ **帯は、レイアウトが印字する物の手前で止まる** (= `clear`)。頁の幅いっぱいに取っていた間は、
        右上のロゴに届いた題と、帯の右端に置く札が、重なりの検査で止まった。帯は題が折れるぶん下へ伸び、
        伸びた先に在る物も避けるので、行と幅は一緒に決める (= 避けて狭くなると、もう 1 行折れることがある)。
        """
        frame, s = self.frame(), self.spacing
        top, first = self.title_row()
        lines = 1
        while True:
            band = Rect(frame.left, top, frame.width, first + (lines - 1) * self.line_height(self.type.title))
            left, right = self.clear(band)
            room = right - left - 2 * s.text_inset
            if sticker:
                room -= self.sticker_width(sticker) + s.gap_m
            room -= self.kicker_lead(kicker)
            needed = self.wraps(title, max(room, 1), self.type.title, bold=True)
            if needed <= lines or band.bottom >= frame.bottom:
                return lines, left, right
            lines = needed

    def title_lines(self, title: str, sticker: str = "", kicker: str = "") -> int:
        """How many lines a page's title breaks into (= `title_band`)."""
        return self.title_band(title, sticker, kicker)[0]

    def pt(self, size: float) -> int:
        """A type size in EMU, refusing anything below the floor."""
        if size < self.type.minimum:
            raise ValueError(f"{size}pt is below the {self.type.minimum}pt floor")
        return pt(size)


DEFAULT = Theme()
