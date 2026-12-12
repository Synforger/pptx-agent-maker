"""A box plot: for each category a box from its first to its third quartile, a line at its median, and whiskers to its extremes.

Called by `place_chart` (= `drawn.DRAWN_KINDS["boxplot"]`). The five numbers are five series, in this order: the smallest,
the first quartile, the median, the third quartile and the largest, one value for each category. A value axis stands at the left
with a faint line at each tick. 箱は 4 分位の範囲 (= 全体の半分が入る)、箱の中の線が中央値、ひげが最小と最大。
"""

from __future__ import annotations

from .....geometry import Rect, cm
from .....parts.elements import TEXT_INSET_Y
from .....parts.page import Page, PageFullError
from ....core.read import Spec
from ....core.registry import PageTypeError
from ..numbers import standing_colour
from .draw import axis_ends, holds, one_line, tile, value_axis, words
from .read import Numbers, name_the_highlight, read_numbers

KIND = "boxplot"
#: 5 つの系列が持つ数の順 (= 最小・第 1 4 分位・中央値・第 3 4 分位・最大)
ORDER = ("the smallest", "the first quartile", "the median", "the third quartile", "the largest")
#: 箱の幅が項目の幅に占める割合と、その上限
BOX_SHARE = 0.5
BOX_LIMIT = cm(3)
#: ひげの先の横線が箱の幅に占める割合
CAP_SHARE = 0.5


def place_boxplot(page: Page, spec: Spec, written: dict, rect: Rect, what: str, look: dict) -> None:
    """Draw a box for each category over a value axis: the one `highlight` names in the accent, the rest in the rule's grey.

    ⚠ **5 つの系列は、小さい方から順に** (= 各項目で 最小 ≤ 第 1 4 分位 ≤ 中央値 ≤ 第 3 4 分位 ≤ 最大)。順が逆の項目は
    止める (= 箱が裏返る)。`labels` は、箱の横に中央値の数字を付けるか。
    """
    numbers = read_numbers(spec, written, what, kind=KIND, series_count=len(ORDER),
                           hint=f" — in this order: {', '.join(ORDER)}")
    name_the_highlight(numbers.highlight, numbers.categories, what, of="category")
    rows = [values for _name, values in numbers.series]
    for index, name in enumerate(numbers.categories):
        column = [row[index] for row in rows]
        if column != sorted(column):
            raise PageTypeError(f"{what}: {name!r} runs {', '.join(f'{value:g}' for value in column)} — the five numbers "
                                f"go up from the smallest to the largest ({', '.join(ORDER)})")
    theme, palette = page.theme, page.theme.palette
    s, line = theme.spacing, theme.line_height()
    low, high, step = axis_ends(min(rows[0]), max(rows[4]))
    figure = lambda value: f"{value:,g}{numbers.unit}"  # noqa: E731
    label_width = max(theme.width(figure(low)), theme.width(figure(high)))
    plot = Rect(rect.left + label_width + s.gap_s, rect.top + line // 2,
                rect.width - label_width - s.gap_s, rect.height - line // 2 - line - s.gap_s)
    slot = plot.width // len(numbers.categories)
    box = min(round(slot * BOX_SHARE), BOX_LIMIT)
    for name in numbers.categories:
        if not holds(page, name, slot, line + 2 * TEXT_INSET_Y):
            raise PageFullError(f"{what}: the category {name!r} has {slot / cm(1):.1f} cm for its name — more room, "
                                "or fewer categories")
    place = value_axis(page, plot, low, high, step, figure, label_width)
    standing = numbers.categories.index(numbers.highlight) if numbers.highlight else None
    for index, name in enumerate(numbers.categories):
        middle = plot.left + slot * index + slot // 2
        fill = standing_colour(page, numbers.highlight_tone) if index == standing else palette.rule
        _one(page, numbers, [row[index] for row in rows], middle, box, place, fill, plot, what, name)
        words(page, Rect(plot.left + slot * index, plot.bottom + s.gap_s, slot, line), name, palette.ink, bold=True)


def _one(page: Page, numbers: Numbers, five: list[float], middle: int, box: int, place, fill: str, plot: Rect,
         what: str, name: str) -> None:
    """One category's box, its median line, its two whiskers with their caps, and its median's figure beside the box."""
    theme, palette = page.theme, page.theme.palette
    thin = theme.spacing.arrow_line
    least, first, median, third, most = (place(value) for value in five)
    # 高い値ほど上なので、頁の縦の位置は第 3 4 分位が小さい
    top, bottom = third, max(first, third + 1)
    for end, edge in ((most, top), (least, bottom)):
        if abs(end - edge) > 0:
            tile(page, Rect(middle - thin // 2, min(end, edge), thin, abs(end - edge)), palette.muted)
        tile(page, Rect(middle - round(box * CAP_SHARE / 2), end - thin // 2, round(box * CAP_SHARE), thin), palette.muted)
    tile(page, Rect(middle - box // 2, top, box, bottom - top), fill)
    tile(page, Rect(middle - box // 2, median - theme.strong_line // 2, box, theme.strong_line),
         palette.words_on(fill, theme.type.body))
    if numbers.labels:
        text = f"{five[2]:,g}{numbers.unit}"
        room = Rect(middle + box // 2 + theme.spacing.gap_s, median - theme.line_height() // 2, theme.width(text),
                    theme.line_height())
        if room.right > plot.right or room.right > middle + plot.width // len(numbers.categories) // 2:
            raise PageFullError(f"{what}: the median of {name!r} has no room beside its box — `labels = false`, or "
                                "more room")
        one_line(page, room, text, palette.muted)
