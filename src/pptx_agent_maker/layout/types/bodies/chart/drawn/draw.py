"""What a chart drawn with shapes puts on the page: a filled rectangle, a few words, and a value axis with its grid.

Called by each kind's file in this folder. 描くのは頁の `polygon` と `Text` だけ (= PowerPoint のグラフの部品は使わない)。
"""

from __future__ import annotations

import math
from typing import Callable

from .....geometry import Rect
from .....parts.elements import TEXT_INSET_Y, Text
from .....parts.page import Page
from ..pointing import nice_step


def tile(page: Page, rect: Rect, colour: str, outline: str = "") -> None:
    """A rectangle filled with `colour`, drawn as a polygon of its four corners (= every shape of a drawn chart is one)."""
    page.polygon(((rect.left, rect.top), (rect.right, rect.top), (rect.right, rect.bottom), (rect.left, rect.bottom)),
                 colour, outline=outline)


def words(page: Page, rect: Rect, text: str, colour: str, *, size: float | None = None, bold: bool = False,
          align: str = "center", middle: bool = True) -> None:
    """Words that wrap inside `rect` (= several lines, e.g. a name and its figure)."""
    size = page.theme.type.body if size is None else size
    page.elements.append(Text("diagram_text", rect, text, size, colour, bold=bold, align=align, middle=middle))


def one_line(page: Page, rect: Rect, text: str, colour: str, *, size: float | None = None, bold: bool = False,
             align: str = "left") -> None:
    """A short name on one line that does not wrap (= beside a mark, or at the foot of a column)."""
    size = page.theme.type.body if size is None else size
    page.elements.append(Text("label", rect, text, size, colour, bold=bold, align=align, middle=True))


def holds(page: Page, text: str, width: int, height: int, *, size: float | None = None) -> bool:
    """Whether `text` set in a box of this size (= with the box's own margins) stays inside it."""
    theme = page.theme
    room = width - 2 * theme.spacing.text_inset
    # 英数字の語は途中で折れない (= 語より狭い枠では、行を数えただけでは収まって見えても、字が枠からはみ出す)
    unbroken = [word for word in text.split() if word.isascii()]
    if room <= 0 or any(theme.width(word, size) > room for word in unbroken):
        return False
    return theme.text_height(text, room, size) <= height - 2 * TEXT_INSET_Y


def axis_ends(low: float, high: float) -> tuple[float, float, float]:
    """The ends of a value axis round numbers from `low` to `high`, and the step between its ticks."""
    if high <= low:
        high = low + 1
    step = nice_step(high - low)
    return math.floor(low / step) * step, math.ceil(high / step) * step, step


def value_axis(page: Page, plot: Rect, low: float, high: float, figure: Callable[[float], str],
               label_width: int) -> Callable[[float], int]:
    """A value axis at the left of `plot`: a faint line and a number at each tick, from `low` to `high` (= both on a tick).

    ⚠ **目盛りの字は、プロットの左の `label_width` に右寄せで置く** (= 呼ぶ側が、いちばん長い字の幅を測って空ける)。
    返すのは、値を頁の縦の位置にする関数 (= 高い値ほど上)。
    """
    s = page.theme.spacing
    line = page.theme.line_height()
    palette = page.theme.palette
    step = nice_step(high - low)
    count = round((high - low) / step)
    place = lambda value: round(plot.bottom - (value - low) / (high - low) * plot.height)  # noqa: E731
    for index in range(count + 1):
        value = low + step * index
        y = place(value)
        tile(page, Rect(plot.left, y - s.hairline // 2, plot.width, s.hairline), palette.rule)
        one_line(page, Rect(plot.left - s.gap_s - label_width, y - line // 2, label_width, line), figure(value),
                 palette.muted, align="right")
    return place
