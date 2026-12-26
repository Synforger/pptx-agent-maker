"""Colours, and the contrast a reader needs between a pair of them (`Palette`, `contrast`). Read by `Theme` and the colour checks."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import ClassVar


def _luminance(colour: str) -> float:
    """How light a colour looks (= the relative luminance of WCAG 2)."""
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(int(colour[index:index + 2], 16)) for index in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(one: str, other: str) -> float:
    """How far apart two colours read (= the contrast ratio of WCAG 2, 1 to 21)."""
    light, dark = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


#: 字と地の明暗差の下限 (= WCAG 2 の AA)。普通の字と、大きい字 (= 18pt 以上、太字なら 14pt 以上)。
#: 組む側 (= `Palette.words_on`) と焼いた後の検査 (= `contrast`) が同じ値を読む
READABLE, READABLE_LARGE = 4.5, 3.0
#: 大きい字の境 (= pt。太字はこの下の値から)。下限と同じく、組む側と検査が同じ値を読む
LARGE_SIZE, LARGE_BOLD = 18.0, 14.0


def reading_floor(points: float | None, bold: bool = False) -> float:
    """The contrast words of this size and weight must reach (= 4.5, or 3 for large words).

    `points` を書いていない字 (= `None`) は大きい側で数える ― 検査が「迷ったら言わない側へ」倒す向きと同じ。
    """
    large = points is None or points >= LARGE_SIZE or (bold and points >= LARGE_BOLD)
    return READABLE_LARGE if large else READABLE


#: 表のセルの地の段の作り方 (= `[theme] shade_look`。先頭が書かない時の物)。`accent` は、いちばん濃い段が差し色そのもので、
#: 字は地の上で読める方の色 (= `Palette.words_on`)。`ink` は、字を本文の色のまま置き、いちばん濃い段をその字が
#: `READABLE` に届く所までにする (= `Palette.shade_top`)
SHADE_LOOKS = ("accent", "ink")

#: 通してよい字の色と地の色の組を書く鍵 (= 案件の `[checks]` の中)
ALLOWED = "contrast_allowed"
_PAIR_COLOUR = re.compile(r"#?([0-9A-Fa-f]{6})")


def allowed_pairs(config: dict) -> tuple[tuple[str, str], ...]:
    """The pairs a project lets through: (the words' colour, the ground's colour), as 6 upper-case hex digits.

    `[checks] contrast_allowed` を読む所はここ 1 つ ― 焼いた後の検査 (= `contrast`) は、これで通す組を決め、
    組む側 (= `Palette.words_on`) は、同じ組なら字の色を寄せない。
    """
    entries = config.get(ALLOWED, [])
    if not isinstance(entries, list):
        entries = [entries]
    pairs = []
    for entry in entries:
        found = [_PAIR_COLOUR.fullmatch(entry.get(key, "")) if isinstance(entry, dict) and isinstance(entry.get(key), str)
                 else None for key in ("words", "ground")]
        if not all(found):
            raise ValueError(
                f"[checks] {ALLOWED}: each pair is {{ words = \"FFFFFF\", ground = \"2E9E5B\" }} "
                f"(= the colour of the words and of the ground they sit on, 6 hex digits each), not {entry!r}")
        pair = tuple(match.group(1).upper() for match in found)
        if pair not in pairs:
            pairs.append(pair)
    return tuple(pairs)


def _towards(colour: str, end: str, share: float) -> str:
    """`colour` moved `share` of the way to `end` (= 0 is `colour`, 1 is `end`)."""
    return "".join(f"{round(low + (high - low) * share):02X}"
                   for low, high in ((int(colour[i:i + 2], 16), int(end[i:i + 2], 16)) for i in (0, 2, 4)))


@dataclass(frozen=True)
class Palette:
    """Colours by meaning, not by name. `good`/`bad` mark a reading, never decoration."""

    ink: str = "1A1A1A"
    muted: str = "6B6B6B"
    accent: str = "1F5FA9"
    good: str = "1F5FA9"
    bad: str = "B3261E"
    band: str = "EAF0F8"
    box: str = "FFF4E5"
    #: 3 つめの薄い地 (= 同じ頁で 3 者を色で分けるとき)。⚠ テンプレートのテーマ色からは読まない ―
    #: 空いている枠には濃い色が入っていることが多く、薄い地のはずが文字の読めない色になる。
    #: 変えるのは案件の `[theme.palette]` だけ
    tint: str = "E8F3EA"
    #: 線表の列を 1 つおきに塗る、ごく薄い地 (= 棒の下に敷く。期間の境が一目で分かるように)。
    #: これも `[theme.palette]` でだけ変える
    wash: str = "F3F3F3"
    rule: str = "D9D9D9"
    paper: str = "FFFFFF"
    #: 検査で通すと決めた字の色と地の色の組 (= `[checks] contrast_allowed`。`allowed_pairs`)。色の役ではなく、
    #: `[theme.palette]` からは書けない ― 資料を組む時に、検査と同じ設定から渡される
    allowed: tuple[tuple[str, str], ...] = ()

    #: 薄い地 (= `box` / `band` / `tint`) の箱と棒が持つ枠の濃さ ― 地の色が白から離れているぶんを、
    #: この倍だけ離す。薄い地は列の地 (`wash`) とも紙とも近く、枠が無いと端が背景に溶ける
    #: (= 実物のデッキで「棒の境が分からない」と差し戻された)。色の役ではないので案件からは
    #: 変えられない ― 案件が地を変えれば、枠はその地から出し直される
    EDGE_DEPTH: ClassVar[float] = 6.0

    def words_on(self, ground: str, points: float | None, bold: bool = False) -> str:
        """The colour of words on a ground a project named: the ink or the paper, whichever reads better.

        ⚠ **地の明るさの境目で選ばない。**境目を数で決めると、境目の近くの色で読めない字が出る。
        本文の色と紙の色の両方を地と比べ、差の大きい方を採る。

        ⚠ **どちらも下限に届かない地では、届くまで色を寄せる。**中ほどの濃さの差し色は、墨とも紙とも
        4.5 に届かず、検査 `contrast` が宣言で組んだ表で当たった。差の大きい方を、地から離れる向き
        (= 黒か白) へ、届く最小の量だけ寄せる。寄せ切っても届かなければ (= 紙が既に白)、もう一方を
        寄せる。届いている地の色は動かさない。

        ⚠ **下限は字の大きさと太さで選ぶ** (= `reading_floor`。検査と同じ決まり)。大きい字と太字は 3 で
        足りるので、3 に届く紙の色は暗い色へ変えない。`points` を書かない字は大きい側で数える。

        ⚠ **検査で通すと決めた組は、組む時も寄せない** (= `allowed`)。選んだ字の色とその地の組が通す組に在れば、
        その色のまま置く。向きが逆の組や、片方の色だけが同じ組は通さない (= 検査と同じ)。
        """
        floor = reading_floor(points, bold)
        ranked = sorted((self.ink, self.paper), key=lambda colour: contrast(ground, colour), reverse=True)
        if (ranked[0].upper(), ground.upper()) in self.allowed:
            return ranked[0]
        for colour in ranked:
            end = "000000" if _luminance(colour) <= _luminance(ground) else "FFFFFF"
            for step in range(self.STEPS + 1):
                moved = _towards(colour, end, step / self.STEPS)
                if contrast(ground, moved) >= floor:
                    return moved
        return ranked[0]

    #: 字の色を寄せる刻み (= 黒か白までをこの数に割る。1 刻みが 1 階調)
    STEPS: ClassVar[int] = 255

    #: 表のセルの地の濃さの段 (= 差し色を紙の色へ、この数に割って薄める。`shade`)
    SHADES: ClassVar[int] = 4

    def shade(self, level: int, look: str = "accent") -> str:
        """The ground of a shaded cell: `level` parts of `SHADES` of the way from the paper to the deepest step (= 0 is the paper).

        いちばん濃い段は `shade_top` が決める (= `look` が `accent` なら差し色そのもの)。段の作り方は `look` で取り替わり、
        表を書く側は `look` の中身を知らない。
        """
        return self.thinned(level / self.SHADES * self.shade_top(look))

    def shade_top(self, look: str) -> float:
        """How much of the accent the deepest step holds (= 1 is the accent itself), for a look of `SHADE_LOOKS`.

        `ink` は、本文の色の字が `READABLE` に届く、いちばん大きい割合 (= 1 に届けば 1)。割合は `STEPS` 刻みで探し、
        紙の上でも届かない本文の色 (= 本文そのものが検査で当たる色) では 0 になる。
        """
        if look == "accent":
            return 1.0
        for step in range(self.STEPS, 0, -1):
            if contrast(self.thinned(step / self.STEPS), self.ink) >= READABLE:
                return step / self.STEPS
        return 0.0

    def shade_words(self, ground: str, look: str, points: float | None, bold: bool = False) -> str:
        """The colour of words on a ground `shade` made: the body colour on `ink`, whichever reads better on `accent`."""
        return self.ink if look == "ink" else self.words_on(ground, points, bold)

    #: 目次の今の章の地 (= 差し色のごく薄い色)。差し色をこの割合だけ紙に混ぜる
    FAINT: ClassVar[float] = 0.07
    #: 枠を色で描くカードの地 (= `card_look = "outlined"`) と、枠を持つ結論の帯の地 (= `band_look = "outlined"`。
    #: 条件の帯は紙の地)。色をこの割合だけ紙に混ぜる ― カードはほぼ白、帯はそれより一段濃い
    CARD_WASH: ClassVar[float] = 0.03
    BAND_WASH: ClassVar[float] = 0.12
    #: 案件が名前を付けた地を「色で何も言わない薄い地」と見る明るさの下限: 作り付けの薄い地
    #: (= `box` / `band` / `tint`) の一番暗い物の明るさに、この倍率を掛けた所 (= 薄い地の色を案件が
    #: 変えれば線も動く)。中くらいの明るさの鮮やかな色は、本文の色の字が読めても薄い地ではない
    PALE_SHARE: ClassVar[float] = 0.9

    def pale(self, colour: str) -> bool:
        """Whether a colour is as near the paper as the palette's own pale grounds (= says nothing by its colour)."""
        return _luminance(colour) >= min(_luminance(c) for c in (self.box, self.band, self.tint)) * self.PALE_SHARE

    def thinned(self, share: float, hue: str | None = None) -> str:
        """A colour mixed into the paper: `share` of it is the colour (= 0 is the paper, 1 the colour).

        色を言わなければ差し色 (= `hue` は、読みの色や灰のように、差し色でない色を薄めたい時)。
        """
        paper, colour = ([int(colour[index:index + 2], 16) for index in (0, 2, 4)]
                         for colour in (self.paper, self.accent if hue is None else hue))
        return "".join(f"{round(low + (high - low) * share):02X}" for low, high in zip(paper, colour))

    def edge(self, ground: str) -> str:
        """The colour of the line round a light ground: the same hue, further from white.

        ⚠ **3 つの成分を同じ倍で離す。**成分ごとに 0 で切ると、中間の明るさの地では切れた成分だけが止まり、色味が
        変わる (= 水色の地に紺の枠、緑の地に黒の枠が付いた)。倍は `EDGE_DEPTH` を上限に、いちばん離れた成分が
        ちょうど 0 に届く所で止める。
        """
        gaps = [255 - int(ground[index:index + 2], 16) for index in (0, 2, 4)]
        depth = min(self.EDGE_DEPTH, 255 / max(*gaps, 1))
        return "".join(f"{round(255 - gap * depth):02X}" for gap in gaps)
