"""What a chart drawn with shapes reads from the manifest: its table of numbers, and the colours and the figures every kind shares.

Called by each kind's file in this folder. 数は普通のグラフと同じ書き方 (= `categories` と `series`、または `data` の CSV) で、
種類ごとに系列の数と値の決まりが違う。ここは読むだけで、頁には何も置かない。
"""

from __future__ import annotations

from dataclasses import dataclass

from .....parts.page import Page
from ....core.read import Spec, only_keys
from ....core.registry import PageTypeError
from ..numbers import (decimal_places, highlight_tone, read_file, read_unit, read_written, standing_colour)
from ..slices import _between as mix

#: 図形で描くグラフが、どの種類でも読むキー
COMMON_KEYS = ("kind", "categories", "series", "data", "unit", "labels")
#: 系列が書けるキーのうち、図形で描く種類には意味の無い物 (= 描き方・第 2 の軸は PowerPoint のグラフの話)
NOT_FOR_DRAWN = ("kind", "on")


@dataclass(frozen=True)
class Numbers:
    """The numbers a drawn chart was written with, checked: its categories, its series and how the figures print."""

    categories: tuple[str, ...]
    #: (系列の名前, 項目ごとの値)
    series: tuple[tuple[str, tuple[float, ...]], ...]
    #: 目立たせる 1 つの名前。書かなければ空
    highlight: str
    #: 目立たせる色の役 (= `highlight_tone`)。書かなければ空で、差し色
    highlight_tone: str
    unit: str
    #: 数字を付けるか
    labels: bool
    #: 小数の桁 (= 全部の値のうち、書かれた桁の最大)
    places: int

    def figure(self, value: float) -> str:
        """A value as it prints: thousands apart, to the places written, then the unit."""
        return f"{value:,.{self.places}f}{self.unit}"


def read_numbers(spec: Spec, written: dict, what: str, *, kind: str, also: tuple[str, ...] = (),
                 series_count: int | None = None, hint: str = "", highlights: bool = True,
                 labels: bool = True) -> Numbers:
    """The table of numbers of a drawn chart, refusing what no kind of them reads.

    `also` は、その種類だけが読むキー。`series_count` を言えば、系列はその数だけ (= 箱ひげ図は 5 つ)。`highlights` が
    偽なら、目立たせる 1 つを言うキーは無い (= 色が値で決まる図)。`labels` が偽なら、数字を付ける・外すキーが無い
    (= 数字を軸で読む図。`labels` を書くと止まる)。
    """
    allowed = {*COMMON_KEYS, *also, *(("highlight", "highlight_tone") if highlights else ())}
    if not labels:
        allowed.discard("labels")
    only_keys(written, allowed, what, f" A {kind} is drawn from its numbers and holds nothing else.{hint}")
    if "data" in written:
        if "categories" in written or "series" in written:
            raise PageTypeError(f"{what}: the numbers come from `data` or from `categories` and `series`, not from both")
        categories, listed = read_file(spec, written["data"], what)
    else:
        categories, listed = read_written(spec, written, what)
        for number, item in enumerate(written["series"], start=1):
            said = [key for key in NOT_FOR_DRAWN if key in item]
            if said:
                raise PageTypeError(f"{what}: series {number} says {', '.join(f'`{key}`' for key in said)}, which is a "
                                    f"way of drawing a PowerPoint chart — a {kind} is drawn as it is")
    toned = [name for name, _values, tone in listed if tone]
    if toned:
        raise PageTypeError(f"{what}: a {kind}'s colours are the rule's — take the `tone` off {', '.join(toned)}")
    if len(set(categories)) != len(categories):
        raise PageTypeError(f"{what}: a category is written twice — each has a name of its own")
    names = [name for name, _values, _tone in listed]
    if len(set(names)) != len(names):
        raise PageTypeError(f"{what}: a series is written twice — each has a name of its own")
    if series_count is not None and len(listed) != series_count:
        raise PageTypeError(f"{what}: a {kind} is drawn from {series_count} series, and {len(listed)} are written{hint}")
    highlight = written.get("highlight", "")
    if not isinstance(highlight, str):
        raise PageTypeError(f"{what}: `highlight` is the name of the one that stands out, not {highlight!r}")
    shown = written.get("labels", True)
    if not isinstance(shown, bool):
        raise PageTypeError(f"{what}: `labels` is true or false, not {shown!r}")
    values = [value for _name, numbers, _tone in listed for value in numbers]
    return Numbers(tuple(categories), tuple((name, numbers) for name, numbers, _tone in listed), highlight,
                   highlight_tone(spec, written, highlight, what) if highlights else "", read_unit(written, what),
                   shown, decimal_places(values))


def name_the_highlight(highlight: str, allowed: tuple[str, ...], what: str, *, of: str) -> None:
    """Refuse a `highlight` that names nothing the chart has (= empty is fine: nothing stands out by name)."""
    if highlight and highlight not in allowed:
        raise PageTypeError(f"{what}: `highlight` is {highlight!r}, and it names one {of} ({', '.join(allowed)})")


def colours(page: Page, count: int, standing: int, tone: str = "") -> tuple[str, ...]:
    """A colour for each of `count` things in order: the `standing` one in the accent (or `tone`), the rest a grey each.

    灰は書いた順に `muted` から `rule` まで等分する (= 隣どうしが同じ濃さにならない。円の切れ目と同じ決まり)。
    """
    palette = page.theme.palette
    others = [index for index in range(count) if index != standing]
    steps = max(len(others) - 1, 1)
    painted = {index: mix(palette.muted, palette.rule, number / steps) for number, index in enumerate(others)}
    painted[standing] = standing_colour(page, tone)
    return tuple(painted[index] for index in range(count))
