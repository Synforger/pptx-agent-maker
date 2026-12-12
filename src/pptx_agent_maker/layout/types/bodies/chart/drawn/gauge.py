"""A gauge: a half-ring dial for each category, filled from the left up to its value between a smallest and a largest.

Called by `place_chart` (= `drawn.DRAWN_KINDS["gauge"]`). The ring is a polygon of short straight edges (= a curve is drawn as a
broken line, one edge to `STEP_DEGREES`); the unfilled part is the rule's grey, the filled part the accent (or the grey
of a dial that does not stand out). The figure stands in the hollow of the ring, the two ends' figures under the ring's ends, and the name under them.
"""

from __future__ import annotations

import math

from .....geometry import Rect, pt
from .....parts.page import Page, PageFullError
from ....core.read import Spec
from ....core.registry import PageTypeError
from ..numbers import read_number, standing_colour
from .draw import one_line, words
from .read import Numbers, name_the_highlight, read_numbers

KIND = "gauge"
#: 弧を折れ線で近似する、1 辺あたりの角度
STEP_DEGREES = 3
#: 輪の太さ (= 外側の半径に対する比)
RING_SHARE = 0.3
#: 値の字が輪の内側の幅に取ってよい割合 (= 弧の端に字が触れない)
FIGURE_SHARE = 0.9
#: 値の範囲の既定
DEFAULT_RANGE = (0, 100)


def place_gauge(page: Page, spec: Spec, written: dict, rect: Rect, what: str, look: dict) -> None:
    """Draw one dial for each category in a row: the track, the filled part, the figure in its hollow, the name below.

    ⚠ **値は `min` から `max` の間だけ** (= 範囲の外の針は、弧の外へ出て何も言えない)。`labels = false` は、輪の両端の
    `min` と `max` の字を外す (= 値の字は外さない。値の無い針は読めない)。
    """
    numbers = read_numbers(spec, written, what, kind=KIND, also=("min", "max"), series_count=1)
    name_the_highlight(numbers.highlight, numbers.categories, what, of="dial")
    low, high = (read_number(written.get(key, default), f"{what}: `{key}`")
                 for key, default in zip(("min", "max"), DEFAULT_RANGE))
    if not low < high:
        raise PageTypeError(f"{what}: `min` ({low}) is below `max` ({high}) — the dial runs from one to the other")
    values = numbers.series[0][1]
    outside = [name for name, value in zip(numbers.categories, values) if not low <= value <= high]
    if outside:
        raise PageTypeError(f"{what}: {', '.join(outside)} falls outside {low} to {high} — a dial shows a value "
                            "between its two ends")
    theme, palette = page.theme, page.theme.palette
    s = theme.spacing
    big = theme.type.heading
    standing = numbers.categories.index(numbers.highlight) if numbers.highlight else 0
    # 輪の空いた所は `rule` の灰なので、目立たせない針は 1 段濃い `muted` (= 灰の濃淡を等分すると、最後の針が空いた所と同じ色になる)
    paint = [standing_colour(page, numbers.highlight_tone) if number == standing else palette.muted
             for number in range(len(values))]
    slot = rect.width // len(values)
    names = max(theme.text_height(name, slot - 2 * s.text_inset) for name in numbers.categories)
    row = theme.line_height(big)
    radius = min(slot // 2 - s.gap_s, rect.height - row - names - s.gap_s)
    ring = round(radius * RING_SHARE)
    hollow = radius - ring
    widest = max(theme.width(numbers.figure(value), big, bold=True) for value in values)
    if hollow < row or widest > _chord(hollow, row) * FIGURE_SHARE:
        raise PageFullError(f"{what}: a dial {2 * radius / pt(1):.0f} pt across has no room in its hollow for its "
                            "figure — more room, or fewer dials")
    top = rect.top + (rect.height - (radius + row + names + 2 * (s.gap_s // 2))) // 2
    for number in range(len(values)):
        room = Rect(rect.left + number * slot, top, slot, rect.height)
        _dial(page, numbers, number, room, (low, high), radius, ring, paint[number], big, names)


def _dial(page: Page, numbers: Numbers, number: int, room: Rect, ends: tuple[float, float], radius: int, ring: int,
          colour: str, big: float, names: int) -> None:
    """One dial in its slot: centred across, the half-ring at the top, then its two ends' figures, then its name."""
    theme, palette = page.theme, page.theme.palette
    low, high = ends
    value, name = numbers.series[0][1][number], numbers.categories[number]
    middle, base = room.left + room.width // 2, room.top + radius
    share = (value - low) / (high - low)
    _band(page, middle, base, radius, radius - ring, 0.0, 1.0, palette.rule)
    if share > 0:
        _band(page, middle, base, radius, radius - ring, 0.0, share, colour)
    hollow, row = radius - ring, theme.line_height(big)
    gap = theme.spacing.gap_s // 2
    across = _chord(hollow, row)
    # 字の枠は、空いた所の半円の中に四隅まで収める (= 輪の塗りに触れると、検査 `contrast` が輪の色を地に取る)
    words(page, Rect(middle - across // 2, base - row, across, row), numbers.figure(value), palette.ink, size=big,
          bold=True)
    if numbers.labels:
        said = [f"{end:,g}{numbers.unit}" for end in ends]
        width = max(ring, *(theme.width(text) for text in said))
        for edge, text in ((middle - radius + ring // 2, said[0]), (middle + radius - ring // 2, said[1])):
            one_line(page, Rect(edge - width // 2, base + gap, width, row), text, palette.muted, align="center")
    words(page, Rect(room.left, base + gap + row + gap, room.width, names), name, palette.ink, bold=True)


def _chord(hollow: int, height: int) -> int:
    """How wide a box `height` tall, standing on the flat side of the half-circle of radius `hollow`, is while its corners stay inside."""
    return round(2 * math.sqrt(max(hollow * hollow - height * height, 0)))


def _band(page: Page, middle: int, base: int, outer: int, inner: int, begin: float, end: float, colour: str) -> None:
    """A piece of the half-ring from `begin` to `end` (= shares of the way from the left end to the right end).

    折れ線の頂点は、左端から `STEP_DEGREES` ごとの角度に置き、両端だけをその間に足す (= 頂点の角度が弧ごとに違うと、
    真上の頂点の高さが弧ごとに EMU 単位でずれ、検査 `near_alignment` が言い出す)。
    """
    grid = [step * STEP_DEGREES / 180 for step in range(1, 180 // STEP_DEGREES) if begin < step * STEP_DEGREES / 180 < end]
    shares = [begin, *grid, end]
    out = [_point(middle, base, outer, share) for share in shares]
    back = [_point(middle, base, inner, share) for share in reversed(shares)]
    page.polygon(out + back, colour)


def _point(middle: int, base: int, radius: int, share: float) -> tuple[int, int]:
    """The point at `share` of the way round the half-ring (= 0 at the left end, 1 at the right) at this radius."""
    angle = math.pi * (1 - share)
    return round(middle + radius * math.cos(angle)), round(base - radius * math.sin(angle))
