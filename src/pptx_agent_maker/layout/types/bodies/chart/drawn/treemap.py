"""A treemap: one rectangle for each category, its area the category's share of the whole.

Called by `place_chart` (= `drawn.DRAWN_KINDS["treemap"]`). PowerPoint's charts have no treemap that a PowerPoint without the
newer chart parts can open, so it is drawn with polygons: the rectangles are laid out by the squarified rule (= as near
squares as the shares allow, the largest at the top left), each with its name and its figure in it.
"""

from __future__ import annotations

from .....geometry import Rect
from .....parts.page import Page, PageFullError
from ....core.read import Spec
from ....core.registry import PageTypeError
from .draw import holds, tile, words
from .read import Numbers, colours, name_the_highlight, read_numbers

#: この種類の名前 (= グラフの `kind` と、エラー文の言い方)
KIND = "treemap"


def place_treemap(page: Page, spec: Spec, written: dict, rect: Rect, what: str, look: dict) -> None:
    """Draw the categories as rectangles of `rect`, the one `highlight` names in the accent and the rest grey.

    ⚠ **値は 0 より大きい数だけ** (= 面積が 0 の四角は描けない)。**四角の名前が収まらなければ止める** (= 名前の無い
    四角は読めない)。数字は収まれば付け、収まらない四角だけ名前だけにする。
    """
    numbers = read_numbers(spec, written, what, kind=KIND, series_count=1)
    name_the_highlight(numbers.highlight, numbers.categories, what, of="category")
    values = numbers.series[0][1]
    below = [category for category, value in zip(numbers.categories, values) if value <= 0]
    if below:
        raise PageTypeError(f"{what}: {', '.join(below)} is 0 or below — a treemap gives each category an area, "
                            "and nothing has none")
    standing = numbers.categories.index(numbers.highlight) if numbers.highlight else 0
    paint = colours(page, len(values), standing, numbers.highlight_tone)
    palette = page.theme.palette
    order = sorted(range(len(values)), key=lambda index: -values[index])
    for index, tile_rect in zip(order, squarify([values[index] for index in order], rect)):
        tile(page, tile_rect, paint[index], outline=palette.paper)
        _name_it(page, numbers, index, tile_rect, paint[index], what)


def squarify(values: list[float], rect: Rect) -> list[Rect]:
    """The rectangle of each value (= given largest first) inside `rect`, as near squares as the shares allow.

    Bruls, Huizing and van Wijk's squarified treemap: a row of tiles is laid along the shorter side of what is left
    while adding the next tile does not make the worst of the row's aspect ratios worse. Every edge is rounded once, so
    neighbours share it and the tiles fill `rect` with no gap.
    """
    total = sum(values)
    scale = rect.width * rect.height / total
    areas = [value * scale for value in values]
    left, top, width, height = float(rect.left), float(rect.top), float(rect.width), float(rect.height)
    placed: list[tuple[float, float, float, float]] = []
    row: list[float] = []
    index = 0
    while index < len(areas):
        side = min(width, height)
        if not row or _worst(row + [areas[index]], side) <= _worst(row, side):
            row.append(areas[index])
            index += 1
            continue
        left, top, width, height = _lay(row, left, top, width, height, placed)
        row = []
    if row:
        _lay(row, left, top, width, height, placed)
    return [Rect(round(x), round(y), round(x + w) - round(x), round(y + h) - round(y)) for x, y, w, h in placed]


def _worst(row: list[float], side: float) -> float:
    """The worst aspect ratio among the tiles of `row` laid along a side of this length (= 1 is a square)."""
    total = sum(row)
    return max(max(side * side * area / (total * total), total * total / (side * side * area)) for area in row)


def _lay(row: list[float], left: float, top: float, width: float, height: float,
         placed: list[tuple[float, float, float, float]]) -> tuple[float, float, float, float]:
    """Lay one row along the shorter side, record its tiles, and return what is left of the room."""
    total = sum(row)
    if width >= height:
        # 縦の列: 高さいっぱいに積み、列の幅は面積の合計から決まる
        column = total / height
        offset = top
        for area in row:
            placed.append((left, offset, column, area / column))
            offset += area / column
        return left + column, top, width - column, height
    line = total / width
    offset = left
    for area in row:
        placed.append((offset, top, area / line, line))
        offset += area / line
    return left, top + line, width, height - line


def _name_it(page: Page, numbers: Numbers, index: int, tile_rect: Rect, colour: str, what: str) -> None:
    """The name of a tile, and under it its figure when the tile has the room."""
    name, figure = numbers.categories[index], numbers.figure(numbers.series[0][1][index])
    both = f"{name}\n{figure}"
    text = both if numbers.labels and holds(page, both, tile_rect.width, tile_rect.height) else name
    if not holds(page, name, tile_rect.width, tile_rect.height):
        raise PageFullError(f"{what}: the tile of {name!r} is too small for its name — more room, or fewer, "
                            "larger categories (= fold the smallest into one named for the rest)")
    words(page, tile_rect, text, page.theme.palette.words_on(colour, page.theme.type.body), align="left", middle=False)
