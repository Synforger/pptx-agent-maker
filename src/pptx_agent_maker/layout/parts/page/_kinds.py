"""What a page is handed and what it hands back: the types, the constants and the small helpers that sit outside the `Page` class.

頁の外の型 (= 呼ぶ側が組んで渡す物と、頁が返す物)。`Page` の各部がここから取る。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

from ...geometry import Rect, cm
from ...tokens import Theme
from ..elements import Mark, Shade, bullet_indent
from ..look import Style


@dataclass(frozen=True)
class Voice:
    """What one person said, in their words, and who said it (= `who` may be left out)."""

    text: str
    who: str = ""
    #: 吹き出しの地の色の役 (= 箱と同じ語彙)
    style: Style = Style()


#: 吹き出し 1 つの幅の下限 (= 本文の大きさで 1 行に 10 字ほど)。マスの幅をこれで割った数が、1 行に並ぶ数
VOICE_WIDTH = cm(5.5)


@dataclass(frozen=True)
class Card:
    """What one box says: a heading, a body under it, the ground it sits on and an icon beside it.

    カードも、流れ図と道のりのノードも、この 1 つの形で書く (= 読み口も置き方も 1 つ)。
    """

    heading: str
    body: str = ""
    #: 地の色の役・アイコン・点線・強調 (= 棒や矢羽根と同じ 1 組)
    style: Style = Style()
    #: 札 (= 薄い灰の地に、色の役の色の枠と太字を 1 行・中央寄せで置く。見出しだけを持つ)
    tag: bool = False
    #: 字の寄せ (= `CARD_ALIGNS`)。札は常に中央
    align: str = "left"
    #: `body` の各行を「•」の行にする (= 本文は行ごとに改行で区切って持つ)
    bullets: bool = False


@dataclass(frozen=True)
class Panel:
    """A box that holds other boxes: a ground and an edge, and a heading in its top left corner.

    中身 (= 段とマス) は持たない。持つのは箱としての見た目だけで、中の割り方は `compose` が自分の段とマスの
    組み方をそのまま使う (= 別の並べ方を作らない)。
    """

    heading: str = ""
    #: 地の色の役・点線・強調 (= カードと同じ読み方。アイコンは持たない)
    style: Style = Style()
    #: 見出しの下の細い線 (= 見出しが在る時だけ)
    rule: bool = False


#: カードの字の寄せ
CARD_ALIGNS = ("left", "center")

def card_text(theme: Theme, card: Card, room: int) -> tuple[int, int]:
    """(the height of the heading, the height of the body) of a card, at this width for its words.

    カードの高さを数える側 (= `card_height`) と、置く側 (= `Page.boxes`) が同じ数を使う。見出しの無いカードは
    見出しの高さが 0、本文の無いカードは本文の高さが 0。札は 1 行で、折れるなら止まる。
    `room` は文字が使える幅 (= 文字の枠は左右に `text_inset` を取る)。
    """
    t = theme.type
    if card.tag:
        if theme.wraps(card.heading, room, t.tag, bold=True) > 1:
            raise PageFullError(
                f"the tag {card.heading!r} does not fit on one line of its box — a tag is a word or two "
                "(= a stage, a number), not a sentence")
        return theme.line_height(t.tag), 0
    head = theme.wrapped_height(card.heading, room, t.heading, bold=True) if card.heading else 0
    # 「•」の行は点の分だけ字が内に入る (= 折り返しもその幅で数える)
    width = max(room - bullet_indent(t.body), 1) if card.bullets else room
    return head, theme.wrapped_height(card.body, width, t.body) if card.body else 0


#: 凡例の点線の見本の長さ (= 色見本の一辺の倍数。1 つぶんでは破線が 2 本しか入らず、点線と読めない)
DOTTED_KEY = 2


def _entries(names: list[str], dotted: str, swatch: int) -> list[tuple[str, int]]:
    """What a legend lists, in order, each with the width of its key: the names of the grounds, then the words of the dotted line (= if it has any)."""
    return [(name, swatch) for name in names] + ([(dotted, swatch * DOTTED_KEY)] if dotted else [])


class Held(str):
    """A table cell that holds a part instead of words (= drawn over the cell as a shape of its own): no words at all.

    印 (= `Mark`) や地の濃さ (= `Shade`) と同じく、字のまま表を通る (= 空の字)。空を許すのはこの型だけ (= `Page.table`)。
    部品はセルの上に別の図形として重ねる (= 書き出しはセルに何も書かない)。
    """

    def __new__(cls) -> "Held":
        return super().__new__(cls, "")


class LaidTable(NamedTuple):
    """Where a table was laid: its frame, its columns' widths, its rows' heights and each row's ground.

    セルが部品を持つ表は、これでセルの矩形と、部品の字が読める地を引く (= `cell`)。区切りの行の地は区切りの地。
    """

    rect: Rect
    widths: tuple[int, ...]
    heights: tuple[int, ...]
    grounds: tuple[str, ...]

    def cell(self, row: int, column: int) -> Rect:
        """The rect of one cell (= row and column from 0), its padding included."""
        return Rect(self.rect.left + sum(self.widths[:column]), self.rect.top + sum(self.heights[:row]),
                    self.widths[column], self.heights[row])


class PageFullError(RuntimeError):
    """Raised when a page is asked for more room than it has left."""
