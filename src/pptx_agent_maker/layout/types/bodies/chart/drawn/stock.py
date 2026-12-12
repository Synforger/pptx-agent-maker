"""A stock chart: for each period a candle, its body from the opening to the closing price, its wick from the low to the high.

Called by `place_chart` (= `drawn.DRAWN_KINDS["stock"]`). python-pptx cannot write a stock chart, so it is drawn with polygons over
a value axis, the same axis a box plot has. The four numbers are four series in this order: the opening price, the high, the
low and the closing price, one value for each category (= a period). A period that closed at or above its opening is drawn in `good`,
one that closed below in `bad`, and a key under the names says which is which.
"""

from __future__ import annotations

from .....geometry import Rect, cm
from .....parts.elements import TEXT_INSET_Y
from .....parts.page import Page, PageFullError
from ....core.read import Spec
from ....core.registry import PageTypeError
from .draw import axis_ends, holds, one_line, tile, value_axis, words
from .read import read_numbers

KIND = "stock"
#: 4 つの系列が持つ数の順 (= 始値・高値・安値・終値。python-pptx の株価チャートと同じ順)
ORDER = ("the opening price", "the high", "the low", "the closing price")
#: 実体の幅が項目の幅に占める割合と、その上限
BODY_SHARE = 0.5
BODY_LIMIT = cm(1)


def place_stock(page: Page, spec: Spec, written: dict, rect: Rect, what: str, look: dict) -> None:
    """Draw a candle for each category over a value axis: up in `good`, down in `bad`, the wick in the muted grey.

    ⚠ **4 つの系列は、始値・高値・安値・終値の順** (= 各期で 安値 ≤ 始値 と終値 ≤ 高値)。外れた期は止める (= 実体が
    ひげの外へ出る)。数字は軸で読む (= `labels` と `highlight` は無い)。
    """
    numbers = read_numbers(spec, written, what, kind=KIND, series_count=len(ORDER), highlights=False, labels=False,
                           hint=f" — in this order: {', '.join(ORDER)}")
    opening, high, low, closing = (values for _name, values in numbers.series)
    for index, name in enumerate(numbers.categories):
        if not low[index] <= min(opening[index], closing[index]) <= max(opening[index], closing[index]) <= high[index]:
            raise PageTypeError(f"{what}: {name!r} opens at {opening[index]:g}, has a high of {high[index]:g} and a low "
                                f"of {low[index]:g}, and closes at {closing[index]:g} — the low is the lowest of the four "
                                "and the high the highest")
    theme, palette = page.theme, page.theme.palette
    s, line = theme.spacing, theme.line_height()
    axis_low, axis_high, step = axis_ends(min(low), max(high))
    figure = lambda value: f"{value:,g}{numbers.unit}"  # noqa: E731
    label_width = max(theme.width(figure(axis_low)), theme.width(figure(axis_high)))
    key = line + s.gap_m
    plot = Rect(rect.left + label_width + s.gap_s, rect.top + line // 2, rect.width - label_width - s.gap_s,
                rect.height - line // 2 - (line + s.gap_s) - key)
    slot = plot.width // len(numbers.categories)
    body = min(round(slot * BODY_SHARE), BODY_LIMIT)
    for name in numbers.categories:
        if not holds(page, name, slot, line + 2 * TEXT_INSET_Y):
            raise PageFullError(f"{what}: the category {name!r} has {slot / cm(1):.1f} cm for its name — more room, "
                                "or fewer categories")
    place = value_axis(page, plot, axis_low, axis_high, step, figure, label_width)
    thin = s.arrow_line
    for index, name in enumerate(numbers.categories):
        middle = plot.left + slot * index + slot // 2
        top, bottom = place(high[index]), place(low[index])
        tile(page, Rect(middle - thin // 2, top, thin, max(bottom - top, 1)), palette.muted)
        rose = closing[index] >= opening[index]
        upper, lower = sorted((place(opening[index]), place(closing[index])))
        tile(page, Rect(middle - body // 2, upper, body, max(lower - upper, 1)), palette.good if rose else palette.bad)
        words(page, Rect(plot.left + slot * index, plot.bottom + s.gap_s, slot, line), name, palette.ink, bold=True)
    _key(page, numbers.series[0][0], numbers.series[3][0], Rect(plot.left, rect.bottom - line, plot.width, line))


def _key(page: Page, opening: str, closing: str, room: Rect) -> None:
    """What the two colours say: a swatch and the two series' names compared (= \"Close ≥ Open\", \"Close < Open\")."""
    theme, palette = page.theme, page.theme.palette
    s = theme.spacing
    x = room.left
    # 鍵は 1 行の高さしか持たない。系列の名前に改行が在っても 1 行に畳む
    closing, opening = " ".join(closing.split()), " ".join(opening.split())
    for colour, text in ((palette.good, f"{closing} ≥ {opening}"), (palette.bad, f"{closing} < {opening}")):
        tile(page, Rect(x, room.top + (room.height - s.swatch) // 2, s.swatch, s.swatch), colour)
        x += s.swatch + s.gap_s
        wide = theme.width(text)
        one_line(page, Rect(x, room.top, wide, room.height), text, palette.muted)
        x += wide + s.gap_m
