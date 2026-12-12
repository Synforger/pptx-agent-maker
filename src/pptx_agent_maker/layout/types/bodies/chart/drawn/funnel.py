"""A funnel: one stage under another, each as wide as its value, the names at the left and the figures at the right.

Called by `place_chart` (= `drawn.DRAWN_KINDS["funnel"]`). A stage is a trapezoid from its own width to the next stage's
width (= the last stage is a rectangle), so the sides run in one slope from the top to the bottom; the sides of a stage
and the top of the next meet. 段の幅は最初の段を 100% とした値の比で、段ごとに最初の段に対する割合を添える。
"""

from __future__ import annotations

from .....geometry import Rect, cm
from .....parts.page import Page, PageFullError
from ....core.read import Spec
from ....core.registry import PageTypeError
from .draw import holds, words
from .read import Numbers, colours, name_the_highlight, read_numbers

KIND = "funnel"


def place_funnel(page: Page, spec: Spec, written: dict, rect: Rect, what: str, look: dict) -> None:
    """Draw the stages of one series from the top down, the one `highlight` names in the accent and the rest grey.

    ⚠ **段は下へ狭まる** (= 前の段より大きい値は漏斗でなくなるので止める)。**最初の段は 0 より大きい** (= 割合の基準)。
    """
    numbers = read_numbers(spec, written, what, kind=KIND, series_count=1)
    name_the_highlight(numbers.highlight, numbers.categories, what, of="stage")
    values = numbers.series[0][1]
    if values[0] <= 0 or min(values) < 0:
        raise PageTypeError(f"{what}: a funnel's first stage is the whole the others are shares of — it is above 0, "
                            "and no stage is below 0")
    wider = [name for name, before, value in zip(numbers.categories[1:], values, values[1:]) if value > before]
    if wider:
        raise PageTypeError(f"{what}: {', '.join(wider)} is larger than the stage before it — a funnel narrows from "
                            "the top to the bottom")
    theme, palette = page.theme, page.theme.palette
    s = theme.spacing
    standing = numbers.categories.index(numbers.highlight) if numbers.highlight else 0
    paint = colours(page, len(values), standing, numbers.highlight_tone)
    figures = [_figure(numbers, index) if numbers.labels else "" for index in range(len(values))]
    names_width = max(theme.width(name) for name in numbers.categories) + 2 * s.text_inset
    figures_width = max(theme.width(text) for text in figures) + 2 * s.text_inset
    band = rect.height // len(values)
    for name in numbers.categories:
        if not holds(page, name, names_width, band):
            raise PageFullError(f"{what}: the stage {name!r} has {band / cm(1):.1f} cm of height for its name — "
                                "more room, or fewer stages")
    left, right = rect.left + names_width + s.gap_m, rect.right - figures_width - s.gap_m
    if right - left < 6 * s.gap_m:
        raise PageFullError(f"{what}: the names and the figures leave the funnel {max(right - left, 0) / cm(1):.1f} cm "
                            "across — more room, or shorter names")
    middle, reach = (left + right) / 2, (right - left) / 2
    for index, (name, value) in enumerate(zip(numbers.categories, values)):
        top = rect.top + index * band
        below = values[index + 1] if index + 1 < len(values) else value
        across, narrow = reach * value / values[0], reach * below / values[0]
        if across or narrow:
            page.polygon(((round(middle - across), top), (round(middle + across), top),
                          (round(middle + narrow), top + band), (round(middle - narrow), top + band)),
                         paint[index], outline=palette.paper)
        words(page, Rect(rect.left, top, names_width, band), name, palette.ink, align="right")
        if figures[index]:
            words(page, Rect(rect.right - figures_width, top, figures_width, band), figures[index], palette.muted,
                  align="left")


def _figure(numbers: Numbers, index: int) -> str:
    """A stage's figure, and for every stage after the first its share of the first (= \"1,200 (40%)\")."""
    values = numbers.series[0][1]
    figure = numbers.figure(values[index])
    return figure if index == 0 else f"{figure} ({values[index] / values[0]:.0%})"
