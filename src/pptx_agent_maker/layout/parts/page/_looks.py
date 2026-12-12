"""The looks of a page: grounds, the legend and the inks that words read in (= the `Page` methods that decide a colour).

`Page` が継ぐ。
"""

from __future__ import annotations

from pathlib import Path

from ...geometry import Rect
from ...tokens import PAPER
from ..elements import Figure, Fill, Text
from ..look import LIGHT, Look, Style, TONES
from ._kinds import _entries


class _Looks:
    """How a box is painted and what a legend lists: grounds, looks, inks and the legend."""

    def ground(self, tone: str, points: float | None = None, bold: bool = False) -> tuple[str, str, str]:
        """(the fill, the colour of words on it, the colour of its edge) for a tone.

        `points` と `bold` は、その地に載せる字の大きさと太さ (= 書かなければ本文の大きさ、太字でない)。
        字の色は大きさと太さで下限が変わる (= `Palette.words_on`)。同じ地に大きさの違う字が載るなら、
        小さい方で渡す。

        Dark grounds take the paper's colour for their words and no edge; light grounds take
        an edge, or they melt into whatever lies behind them.
        """
        p = self.theme.palette
        if tone == PAPER:
            # 紙の色そのものは自分の枠を導けない (= 白の枠は白) ので、列の地の枠を借りる
            return p.paper, p.ink, p.edge(p.wash)
        if tone in LIGHT:
            fill = getattr(p, tone)
            return fill, p.ink, p.edge(fill)
        # 濃い役の地と、案件が意味の名前を付けた地: 字は読める方の色、本文の色の字が乗る薄い地は枠を持つ
        # (= 差し色は案件が変えるので、濃いとは限らない。白を決め打つと薄い差し色で字が溶けた)
        fill = ({"accent": p.accent, "good": p.good, "bad": p.bad}[tone] if tone in TONES
                else dict(self.theme.grounds)[tone])
        words = p.words_on(fill, self.theme.type.body if points is None else points, bold)
        return fill, words, p.edge(fill) if words == p.ink else ""

    def _legend_layout(self, rect: Rect, entries: list[tuple[str, int]], *, down: bool = False):
        """Where each entry of a legend goes: (name, left, top, width) per entry, in rows of as many columns as fit.

        項は (言葉, 見本の幅)。見本は段をまたいで揃う (= 同じ列の見本は同じ左、同じ段は同じ上。名前の長さが違っても
        段どうしの見本がずれない)。並べ方は 2 つで、段の少ない方を取る (= 同じなら 1 つ目):
        1. 列ごとに幅を持つ列。列の幅はその列でいちばん広い項で、入る列の数のうち一番多い物 (= 1 段に収まる凡例は、
           詰めて並べた今までのまま)
        2. 等しい幅の列の格子 (`_legend_spans`)。長い項は要る数だけ列をまたぐ (= 名前の長い項が 1 つあると、1 では
           その項の列が広がって列の数が減り、段が増える)
        `down` は 1 列 (= 上から下へ並べる)。
        """
        s = self.theme.spacing
        line = self.theme.line_height(self.theme.type.body)
        names = [name for name, _key in entries]
        wides = [key + s.gap_s + self.theme.width(name, self.theme.type.body) for name, key in entries]
        columns = 1 if down else self._legend_columns(wides, rect.width)
        spans = None if down else self._legend_spans(wides, rect.width)
        if spans is not None and spans[-1][1] + 1 < -(-len(wides) // columns):
            for name, (left, row, wide) in zip(names, spans):
                yield name, rect.left + left, rect.top + line * row, wide
            return
        widths = [max(wides[column::columns]) for column in range(columns)]
        lefts = [rect.left + sum(widths[:column]) + s.gap_m * column for column in range(columns)]
        for number, (name, wide) in enumerate(zip(names, wides)):
            yield name, lefts[number % columns], rect.top + line * (number // columns), wide

    def _legend_spans(self, wides: list[int], room: int) -> list[tuple[int, int, int]] | None:
        """A legend on a grid of equal columns, each entry across as many as it needs: (left, line, width) per entry, with the fewest lines (= the most columns among those). None when no grid holds the widest entry."""
        gap = self.theme.spacing.gap_m
        best: list[tuple[int, int, int]] | None = None
        for columns in range(len(wides), 0, -1):
            unit = (room - gap * (columns - 1)) // columns
            if unit <= 0:
                continue
            spans = [-(-(wide + gap) // (unit + gap)) for wide in wides]
            if max(spans) > columns:
                continue
            placed, row, at = [], 0, 0
            for span in spans:
                if at + span > columns:
                    row, at = row + 1, 0
                placed.append((at * (unit + gap), row, span * unit + (span - 1) * gap))
                at += span
            if best is None or placed[-1][1] < best[-1][1]:
                best = placed
        return best

    def _legend_columns(self, wides: list[int], room: int) -> int:
        """How many columns a legend of entries this wide runs in at this width: the most that fit, at least one."""
        gap = self.theme.spacing.gap_m
        for columns in range(len(wides), 1, -1):
            if sum(max(wides[column::columns]) for column in range(columns)) + gap * (columns - 1) <= room:
                return columns
        return 1

    def legend_height(self, width: int, names: list[str], *, dotted: str = "", down: bool = False) -> int:
        """How tall a legend of these names (and the words of its dotted line, if any) runs at this width."""
        line = self.theme.line_height(self.theme.type.body)
        entries = _entries(names, dotted, self.theme.spacing.swatch)
        tops = [top for _n, _x, top, _w in self._legend_layout(Rect(0, 0, width, line), entries, down=down)]
        return max(tops) + line

    def legend_width(self, names: list[str], *, dotted: str = "") -> int:
        """How wide the longest entry of a legend runs (= what a legend set one name to a line needs)."""
        s = self.theme.spacing
        return max(key + s.gap_s + self.theme.width(name, self.theme.type.body) for name, key in _entries(names, dotted, s.swatch))

    def look(self, style: Style, points: float | None = None, bold: bool = False) -> Look:
        """How a box, a bar or an arrowhead is painted, from the looks every one of them takes.

        `tentative` (= 点線) は地を紙の色にし、字と枠を点線にする ― 決まった物の隣で同じ重さに見えないように。
        点線の色は資料の `tentative_look` が決める (= `muted` は灰、`toned` は色の役の色 ― 色の意味を保つ。
        読めない色の役は `tone_ink` が本文の色に倒す)。`strong` (= 強調) は枠を本文の色の太い線にする
        (= 地の色を変えずに目を集める)。
        """
        p = self.theme.palette
        if style.tentative:
            ink = self.tone_ink(style.tone, points, bold) if self.theme.tentative_look == "toned" else p.muted
            fill, outline = p.paper, ink
        else:
            fill, ink, outline = self.ground(style.tone, points, bold)
        if style.strong:
            outline = ink if style.tentative else p.ink
        return Look(fill, ink, outline, dashed=style.tentative, heavy=style.strong)

    def outlined_look(self, style: Style, points: float | None = None, bold: bool = False) -> tuple[Look, str]:
        """How a card is painted when its colour goes to its line (= `card_look = "outlined"`): the look, and the heading's colour.

        色を運ぶ役 (= `accent` / `good` / `bad`、作り付けの薄い地ほど紙に近くない地に名前を付けた物) は、地を
        色のごく薄い色にし、その色が枠を持つ。見出しの字は紙の上で読めればその色、読めない明るい色なら本文の色
        (= 本文は本文の色のまま)。色が意味を言う物は、塗らずに線と字で言う。意味を持たない薄い地 (= `box` /
        `band` / `tint`、それと同じくらい紙に近い地に名前を付けた物) は、もう「ほぼ紙の色に枠」なので今までのまま。`tentative` (= 内容未定) は本文の色の線と字 (= 色の役の外にある「まだ決まって
        いない」を、黒で言う。点線にはしない ― 色が言う)。資料の `tentative_look = "toned"` では、色の役の色の
        点線の枠と見出しで、地は紙の色 (= 色の意味を保ったまま、決まっていないと言う)。`strong` は線を太くする (= 色は変えない)。
        `points` と `bold` は、地に載る字の大きさと太さ (= `ground` と同じ。今までのままの地の判定に使う)。
        """
        p = self.theme.palette
        head = self.tone_ink(style.tone, points, bold)
        if style.tentative:
            if self.theme.tentative_look == "toned":
                return Look(p.paper, p.ink, head, dashed=True, heavy=style.strong), head
            return Look(p.paper, p.ink, p.ink, heavy=style.strong), p.ink
        fill = self.ground(style.tone, points, bold)[0]
        # 名前を付けた地は、作り付けの薄い地ほど紙に近くなければ色を運ぶ (= 枠がその色になる)。見出しの字は
        # 紙の上で読める色のまま (= 明るい色の字は紙に溶けるので、本文の色)
        if self.carries_colour(style.tone, points, bold) or (style.tone not in LIGHT and not p.pale(fill)):
            return Look(p.thinned(p.CARD_WASH, fill), p.ink, fill, heavy=style.strong), head
        return self.look(style, points, bold), head

    def carries_colour(self, tone: str, points: float | None = None, bold: bool = False) -> bool:
        """Whether a tone is a colour in itself (= `accent` / `good` / `bad`, a ground the project named that is deep), not a pale ground.

        薄い地 (= `box` / `band` / `tint`、字が本文の色で読める地に名前を付けた物) は、意味を持たない地の色。
        `points` と `bold` は `ground` と同じ (= 名前を付けた地が薄いかは、載る字の大きさと太さで決まる)。
        """
        return tone not in LIGHT and (tone in TONES or not self.ground(tone, points, bold)[2])

    def tone_ink(self, tone: str, points: float | None = None, bold: bool = False) -> str:
        """The colour words and lines take for a tone on the paper: the colour itself where the tone carries one, else the ink.

        カードの見出しの色 (= `outlined_look`)、文章の字の色、矢印の線の色が、この 1 つの決まりを読む。薄い地は
        紙の上の字にすると読めないので、本文の色のまま。
        """
        return self.ground(tone, points, bold)[0] if self.carries_colour(tone, points, bold) else self.theme.palette.ink

    def _lead(self, icon: tuple[Path, float] | None, size: float) -> int:
        """How much room the words give an icon set in front of them (= none without one)."""
        return self.theme.line_height(size) + self.theme.spacing.gap_s if icon else 0

    def _lead_icon(self, rect: Rect, left: int, icon: tuple[Path, float] | None, size: float) -> None:
        """Put an icon in front of a name inside a bar or an arrowhead, at the height of the words."""
        if not icon:
            return
        side = self.theme.line_height(size)
        source, aspect = icon
        square = Rect(left, rect.top + (rect.height - side) // 2, side, side)
        self.elements.append(Figure("icon", square.fit(aspect), Path(source), aspect))

    def legend(self, rect: Rect, names: list[str], *, dotted: str = "", down: bool = False) -> None:
        """What each named ground means: a swatch and its name, left to right (= `down`: top to bottom), in the order declared.

        `dotted` は点線の意味の言葉。書けば、凡例の終わりに点線の見本とその言葉を 1 項足す (= 見本の線は、矢印の
        点線と同じ色と太さ)。
        """
        t, s, p = self.theme.type, self.theme.spacing, self.theme.palette
        line = self.theme.line_height(t.body)
        entries = _entries(names, dotted, s.swatch)
        for number, (label, x, y, wide) in enumerate(self._legend_layout(rect, entries, down=down)):
            key = entries[number][1]
            if number < len(names):
                fill, _words, edge = self.ground(label)
                self.elements.append(Fill("swatch", Rect(x, y + (line - s.swatch) // 2, s.swatch, s.swatch),
                                          fill, outline=edge))
            else:
                self.line((x, y + line // 2), (x + key, y + line // 2), dashed=True)
            self.elements.append(Text("label", Rect(x + key + s.gap_s, y, wide - key - s.gap_s, line),
                                      label, t.body, p.ink))

    def reads_ink(self, style: Style) -> bool:
        """Whether words in the body's ink read straight on the ground a box of this style paints.

        濃い地の箱 (= 塗りのカードの資料で、差し色などの役の箱) は、字を紙の色で置く。箱が自分で持つ字は
        それで読めるが、箱の中へ直に置かれる別の字は本文の色なので、読めない。
        """
        if self.theme.card_look == "outlined" or style.tentative:
            return True
        return self.look(style, self.theme.type.body).ink == self.theme.palette.ink

    def _role_colour(self, role: str) -> str:
        """The palette's colour for a role a mark or its name is written in."""
        p = self.theme.palette
        return {"ink": p.ink, "muted": p.muted, "accent": p.accent}[role]
