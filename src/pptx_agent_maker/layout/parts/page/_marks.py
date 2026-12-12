"""The marks of a diagram on a page: markers, bars, spans, lines, circles, polygons, ticks, rules, labels, lanes (= the `Page` methods a timeline, a flow or a drawn chart draws with).

`Page` が継ぐ。
"""

from __future__ import annotations

from typing import Sequence

from ...geometry import Rect
from ...tokens import divides
from ..elements import Bar, Diamond, Ellipse, Fill, Line, Polygon, Text, Tick
from ..look import Style, TONES


class _Marks:
    """The marks a diagram is drawn with: markers, bars, lines, circles, ticks, rules, labels and lanes."""

    def drew_a_diagram(self) -> None:
        """Declare that this page shows a structure with shapes themselves (= a timeline's bars, overlapping circles, boxes joined across rows and columns).

        図解は、形そのもので仕組みや関係を見せる物。置いた側にしか分からないので、型が
        ここで宣言する (= 宣言しない頁は、絵もグラフも持たないまま `build` に拒まれる)。
        ⚠ **一列に並べた文字の箱を矢印や線でつないだ物 (= 流れ・道のり・輪・木) では呼ばない。**
        読まれるのは箱の中の文字で、形は見せていないからだ。
        """
        self._figures += 1

    def marker(self, rect: Rect, text: str) -> None:
        """A single character carrying direction (= the arrow between two stages).

        ⚠ **矢印は図形で描かない。**プリセットの矢印 1 つで PowerPoint が修復を
        言い出した実例があるので、向きは文字で置く。小さい灰色の字のままだと頁の上で
        見えないので、本文と同じ濃さで大きく置く。
        """
        t, p = self.theme.type, self.theme.palette
        self.elements.append(Text("marker", rect, text, t.marker, p.ink, bold=True, align="center"))

    def stage(self, rect: Rect, name: str) -> None:
        """What one stage of a flow is called: the heading its nodes hang under."""
        t, p = self.theme.type, self.theme.palette
        self.elements.append(Text("stage", rect, name, t.stage, p.ink, bold=True, align="center"))

    def bar(self, rect: Rect, text: str, style: Style = Style(), *, size: float | None = None,
            words: int | None = None) -> None:
        """Something that takes a stretch of time, with its name on it.

        `style.tone` は地の色の役 (= `TONES`。箱と同じ語彙)。薄い地の棒は、地を濃くした色の枠を持つ ―
        列の薄い地の上に置かれるので、枠が無いと端が背景に溶ける。資料の `bar_look = "outlined"` では、
        色を運ぶ役の棒は地ではなく枠で色を言い、地・枠・字の色はカードの `outlined` と同じ決まり
        (= `outlined_look`) を読む。
        `style.tentative` は**点線の枠** (= 在れば / 内容未定)。地は紙の色なので、決まった棒の
        隣に置いても同じ重さに見えない ― 塗らずに透かすと、後ろを通る日付の線が名前を貫く。

        ⚠ **文字は棒の中に持たせる** (= 別の枠にしない)。人が PowerPoint で棒を動かすとき、
        文字が置き去りにならない。アイコンは名前の前に、字の高さで置く。

        `words` を書けば、名前を棒の上の余白 (= `bar_pad_y`) の下から、その高さの帯の中に置く (= 名前の下に段を
        持つ棒。カードの `boxes(..., words=)` と同じ言い方)。アイコンはその帯の縦の真ん中。書かなければ縦の真ん中。
        """
        size = self.theme.type.body if size is None else size
        look = self.outlined_look(style, size)[0] if self.theme.bar_look == "outlined" else self.look(style, size)
        # アイコンの幅は置く前に決まる (= 字の高さ)。先に測って、棒は 1 度で書く
        self.elements.append(Bar("bar", rect, text, size, look.ink, fill=look.fill, outline=look.outline,
                                 dashed=look.dashed, heavy=look.heavy, lead=self._lead(style.icon, size),
                                 words=words))
        band = rect if words is None else Rect(rect.left, rect.top + self.theme.spacing.bar_pad_y, rect.width, words)
        self._lead_icon(band, rect.left + self.theme.spacing.bar_pad_x, style.icon, size)

    def chevron(self, rect: Rect, text: str, style: Style, *, shape: str, size: float) -> None:
        """One stage of a road to a goal: an arrowhead with its name inside it.

        `shape` は `home` (= 最初の段、左が平ら) か `chevron` (= 2 段目から、左が切り欠き)。
        アイコンは名前の前に、切り欠きの内側から置く。
        """
        look = self.look(style, size, True)
        self.elements.append(Bar("chevron", rect, text, size, look.ink, fill=look.fill, outline=look.outline,
                                 dashed=look.dashed, heavy=look.heavy, bold=True, shape=shape,
                                 lead=self._lead(style.icon, size)))
        notch = self.theme.spacing.chevron_point if shape == "chevron" else 0
        self._lead_icon(rect, rect.left + notch + self.theme.spacing.bar_pad_x, style.icon, size)

    def span(self, rect: Rect, text: str, *, size: float | None = None) -> None:
        """What a stretch of periods is like (= movable, fixed), laid over the columns."""
        p = self.theme.palette
        size = self.theme.type.body if size is None else size
        self.elements.append(Bar("span", rect, text, size, p.ink, fill=p.rule))

    def period(self, rect: Rect, name: str, *, size: float | None = None) -> None:
        """What one column of a timeline is called, in a cell of its own (= a table's heading row)."""
        p = self.theme.palette
        size = self.theme.type.body if size is None else size
        self.elements.append(Bar("period", rect, name, size, p.words_on(p.accent, size, True),
                                 fill=p.accent, bold=True))

    def stripe(self, rect: Rect) -> None:
        """The faint ground under every other column, so the eye can follow a period down the page."""
        self.elements.append(Fill("stripe", rect, self.theme.palette.wash))

    def line(self, start: tuple[int, int], end: tuple[int, int], *, arrow: bool = False,
             tone: str | None = None, corners: Sequence[tuple[int, int]] = (),
             hops: Sequence[tuple[int, int]] = (), hop: int = 0, begins_on: tuple[Rect, int] | None = None,
             ends_on: tuple[Rect, int] | None = None, dashed: bool = False) -> None:
        """A thin line in the colour of quiet ink (= what joins things, not a thing itself).

        `tone` を書けば、その色の役の線 (= `tone_ink`)。矢じりも線と同じ色。`corners` は始まりと終わりの間の曲がり角
        (= 頁の上の点。順に、横と縦を交互に進む直角の折れ線)。`hops` は、別の線と交わってこの線が半径 `hop` の
        半円で跳び越す所 (= この線の上の点)。`begins_on` と `ends_on` は、線の両端が付く箱とその辺 (= 辺の真ん中から
        出入りする曲がる線が、箱を動かすと付いて来るように)。
        """
        points = [start, *corners, end]
        if corners or hops:
            for first, second in zip(points, points[1:]):
                if first[0] != second[0] and first[1] != second[1]:
                    raise ValueError(f"a bent line runs along an axis between its corners: {first} to {second} does not")
        left, right = min(x for x, _ in points), max(x for x, _ in points)
        top, bottom = min(y for _, y in points), max(y for _, y in points)
        self.elements.append(Line("line", Rect(left, top, right - left, bottom - top), start, end,
                                  self.tone_ink(tone) if tone else self.theme.palette.muted, arrow=arrow,
                                  corners=tuple((x - start[0], y - start[1]) for x, y in corners),
                                  hops=tuple((x - start[0], y - start[1]) for x, y in hops), hop=hop if hops else 0,
                                  begins_on=begins_on, ends_on=ends_on, dashed=dashed))

    def words(self, rect: Rect, text: str, size: float, *, bold: bool = False, align: str = "center") -> None:
        """Words that name a part of a diagram (= a circle's name, what two circles share, a mark on a picture)."""
        self.elements.append(Text("diagram_text", rect, text, size, self.theme.palette.ink, bold=bold, align=align))

    def circle(self, rect: Rect, tone: str, *, clear: float = 0.0) -> None:
        """A circle on the ground of a tone, with that ground's edge."""
        fill, _words, edge = self.ground(tone)
        self.elements.append(Ellipse("circle", rect, fill, edge, clear))

    def polygon(self, points: Sequence[tuple[int, int]], colour: str, *, outline: str = "") -> None:
        """A shape of straight edges through the points (= on the page, in order), filled with a colour.

        曲がりのある形 (= 帯・弧) は、短い辺を多く並べて近似する。点は 3 つ以上で、全部が 1 つの線の上に並ぶ形は描けない。
        """
        if len(points) < 3:
            raise ValueError(f"a polygon has at least three points, and {len(points)} were given")
        across, down = [x for x, _ in points], [y for _, y in points]
        box = Rect(min(across), min(down), max(across) - min(across), max(down) - min(down))
        if not box.width or not box.height:
            raise ValueError("a polygon whose points all lie on one line has no area to fill")
        self.elements.append(Polygon("polygon", box, tuple((int(x), int(y)) for x, y in points), colour, outline))

    def diamond(self, rect: Rect, *, role: str = "accent") -> None:
        """A point in time, drawn in the square given, in the colour of a role (= `ink` / `muted` / `accent`)."""
        self.elements.append(Diamond("diamond", rect, self._role_colour(role)))

    def tick(self, rect: Rect, *, role: str = "muted") -> None:
        """A point in time that is done: a tick drawn in the square given, in the colour of a role."""
        self.elements.append(Tick("tick", rect, self._role_colour(role)))

    def rule(self, rect: Rect, *, weight: str = "light") -> None:
        """A thin line. `light` divides lanes, `firm` marks where one period ends and the next
        begins, `strong` is a date that cuts across the page."""
        p = self.theme.palette
        kind, colour = {"light": ("rule", p.rule), "firm": ("edge", p.muted),
                        "strong": ("line", p.accent)}[weight]
        self.elements.append(Fill(kind, rect, colour))

    def label(self, rect: Rect, text: str, *, align: str = "left", role: str = "ink",
              size: float | None = None, bold: bool | None = None) -> None:
        """A short name on one line: beside a bar or a mark, or at the head of a column.

        `role` は色の役 (= `ink` / `muted` / `accent`)。`accent` は頁を横切る日付の名前で、太字。
        `bold` を言えば、役に依らずその太さ (= 下へ流れる流れ図の、段の名前)。

        ⚠ **折り返さない。**隣の物に付く名前なので、長すぎれば横へ伸びる ― 2 行に折ると
        下の段に乗る。
        """
        size = self.theme.type.body if size is None else size
        self.elements.append(Text("label", rect, text, size, self._role_colour(role),
                                  bold=role == "accent" if bold is None else bold, align=align))

    def lane(self, rect: Rect, name: str) -> None:
        """What one lane of a timeline is (= who, or which line of work)."""
        t, p = self.theme.type, self.theme.palette
        self.elements.append(Text("lane", rect, name, t.stage, p.ink, bold=True))

    def backdrop(self, rect: Rect, tone: str) -> None:
        """A ground laid under boxes (= the ground of its tone, with that ground's edge).

        背景なので、箱がその上に重なるのが正常 (= 入れ物の地と同じ)。置くのは箱より先 (= 下の層)。
        """
        fill, _words, edge = self.ground(tone)
        self.elements.append(Fill("backdrop", rect, fill, outline=edge))
