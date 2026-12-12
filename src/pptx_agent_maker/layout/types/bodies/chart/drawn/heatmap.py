"""A heatmap: a grid of cells, one for each series (= a row) and category (= a column), each as deep as its value.

Called by `place_chart` (= `drawn.DRAWN_KINDS["heatmap"]`). The depth runs from the faint ground (`wash`) at the smallest
value to the accent at the largest, over every value of the table, and a small key under the grid says what the ends are.
色は値で決まるので、目立たせる 1 つを言うキー (`highlight`) は無い。
"""

from __future__ import annotations

from .....geometry import Rect, pt
from .....parts.page import Page, PageFullError
from ....core.read import Spec
from .draw import holds, one_line, tile, words
from .read import Numbers, mix, read_numbers

KIND = "heatmap"
#: 凡例の色見本の数 (= 最小から最大までを等分した色を並べる)
KEY_STEPS = 5


def place_heatmap(page: Page, spec: Spec, written: dict, rect: Rect, what: str, look: dict) -> None:
    """Draw the table as a grid: the rows' names at the left, the columns' names above, a figure in each cell.

    ⚠ **値の最大と最小を、表の全部の値から取る** (= 行ごとに取ると、行どうしの濃さが比べられない)。**名前と数字が
    収まらなければ止める** (= 数字を付けない `labels = false` か、より広い枠に)。
    """
    numbers = read_numbers(spec, written, what, kind=KIND, highlights=False)
    theme, palette = page.theme, page.theme.palette
    s, line = theme.spacing, theme.line_height()
    values = [value for _name, row in numbers.series for value in row]
    low, high = min(values), max(values)
    names_width = max(theme.width(name, bold=True) for name, _row in numbers.series) + 2 * s.text_inset
    head, key = line + 2 * s.cell_pad_y, line + s.gap_m
    columns, rows = len(numbers.categories), len(numbers.series)
    wide, tall = (rect.width - names_width) // columns, (rect.height - head - key) // rows
    sample = max((numbers.figure(value) for value in values), key=len) if numbers.labels else ""
    for name in numbers.categories:
        if not holds(page, name, wide, head + line):
            raise PageFullError(f"{what}: the column {name!r} has {wide / pt(1):.0f} pt of width for its name "
                                "— more room, or fewer columns")
    if tall < line or (sample and not holds(page, sample, wide, tall)):
        raise PageFullError(f"{what}: a cell of {rows} rows and {columns} columns is too small for its figure — more "
                            "room, `labels = false`, or fewer cells")
    left, top = rect.left + names_width, rect.top + head
    for number, name in enumerate(numbers.categories):
        words(page, Rect(left + number * wide, rect.top, wide, head), name, palette.ink, bold=True)
    for row, (name, row_values) in enumerate(numbers.series):
        y = top + row * tall
        words(page, Rect(rect.left, y, names_width, tall), name, palette.ink, bold=True, align="right")
        for column, value in enumerate(row_values):
            cell = Rect(left + column * wide, y, wide, tall)
            colour = _depth(page, value, low, high)
            tile(page, cell, colour, outline=palette.paper)
            if numbers.labels:
                words(page, cell, numbers.figure(value), palette.words_on(colour, theme.type.body))
    _key(page, numbers, Rect(left, top + rows * tall + s.gap_m, columns * wide, line), low, high)


def _depth(page: Page, value: float, low: float, high: float) -> str:
    """The colour of a value: `wash` at the lowest, the accent at the highest (= the accent when all are alike)."""
    palette = page.theme.palette
    return mix(palette.wash, palette.accent, (value - low) / (high - low) if high > low else 1.0)


def _key(page: Page, numbers: Numbers, room: Rect, low: float, high: float) -> None:
    """The key under the grid: the smallest figure, the colours from there to the largest, and the largest figure."""
    theme, palette = page.theme, page.theme.palette
    swatch, gap = theme.spacing.swatch, theme.spacing.gap_s
    smallest, largest = numbers.figure(low), numbers.figure(high)
    width_low, width_high = theme.width(smallest), theme.width(largest)
    x = room.left
    one_line(page, Rect(x, room.top, width_low, room.height), smallest, palette.muted)
    x += width_low + gap
    for step in range(KEY_STEPS):
        tile(page, Rect(x, room.top + (room.height - swatch) // 2, swatch, swatch),
             _depth(page, low + (high - low) * step / (KEY_STEPS - 1), low, high) if high > low else palette.accent,
             outline=palette.paper)
        x += swatch
    one_line(page, Rect(x + gap, room.top, width_high, room.height), largest, palette.muted)
