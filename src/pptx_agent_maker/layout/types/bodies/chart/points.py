"""A chart of points (= `scatter`, and `bubble`, whose points also carry a size): its series read, the plot of its named
points worked out, their names set beside them.

Called by `place_chart` when `kind = "scatter"` or `kind = "bubble"`.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, replace
from pathlib import Path

from ....geometry import Rect, pt
from ....parts.elements import Label, Plane, Series
from ....parts.page import Page, PageFullError
from ....parts.scales import Linear
from ...core.read import Spec, only_keys, read_tone
from ...core.registry import PageTypeError
from .numbers import decimal_places, highlight_tone, read_cell, read_number, series_colour
from .pointing import nice_step

#: 点のグラフが読むキー (= 項目も、棒に付ける数字も、柱を指す注記も持たない)
POINT_KEYS = ("kind", "x", "y", "series", "data", "highlight", "highlight_tone", "grid")
#: 点の印の大きさ (pt)。点の横の言葉を置く場所は、この大きさから計算する (= 書き出す側の既定と同じ)
MARK = 7
#: 点のグラフの系列が読むキー
POINT_SERIES_KEYS = ("name", "points", "tone")
#: 泡のグラフが読まないキー (= 数は CSV に書けない。点が x と y のほかに大きさを持つので、列で並べられない)
BUBBLE_NOT = ("data",)


@dataclass(frozen=True)
class _Points:
    """What a scatter wrote, checked."""

    #: 横の軸と縦の軸の名前
    titles: tuple[str, str]
    #: 描く形の系列 (= 色まで決まっている。点の名前の字はまだ無い)
    series: tuple[Series, ...]
    #: 系列ごとの、点の名前 (= 付けない点は空)
    names: tuple[tuple[str, ...], ...]
    grid: bool

    @property
    def named(self) -> bool:
        return any(name for names in self.names for name in names)


def read_points(page: Page, spec: Spec, written: dict, what: str, *, sized: bool = False) -> _Points:
    """A scatter as written, checked: the names of its two axes, the series as they are drawn, and each point's name.

    `sized` は泡のグラフ (= 点が [x, y, 大きさ])。名前を付けた点は持たない (= 泡の大きさが点の横の言葉の場所を動かす)。
    """
    kind = "bubble" if sized else "scatter"
    keys = tuple(key for key in POINT_KEYS if not (sized and key in BUBBLE_NOT))
    unknown = sorted(set(written) - set(keys))
    if unknown:
        raise PageTypeError(
            f"{what}: a {kind} does not take {', '.join(unknown)} (= it takes {', '.join(keys)}) — "
            "it has no categories, no number beside a bar and no column to point at")
    titles = []
    for axis in ("x", "y"):
        title = written.get(axis)
        if not isinstance(title, str) or not title.strip():
            raise PageTypeError(f"{what}: `{axis}` is the name of the {axis} axis, with its unit — "
                                f"a {kind} that does not say what its axes are cannot be read")
        titles.append(title.strip())
    grid = written.get("grid", False)
    if not isinstance(grid, bool):
        raise PageTypeError(f"{what}: `grid` is true or false, not {grid!r}")
    if "data" in written:
        if "series" in written:
            raise PageTypeError(f"{what}: the numbers come from `data` or from `series`, not from both")
        series = _points_from_file(spec, written["data"], what)
    else:
        series = _points_written(spec, written, what, sized)
    names = [name for name, _points_, _tone, _named in series]
    if len(set(names)) != len(names):
        raise PageTypeError(f"{what}: a series is written twice — each has a name of its own")
    highlight = written.get("highlight", "")
    if not isinstance(highlight, str) or (highlight and highlight not in names):
        raise PageTypeError(f"{what}: `highlight` is {highlight!r}, which is not one of the series "
                            f"({', '.join(names)})")
    toned = [name for name, _points_, tone, _named in series if tone]
    if highlight and toned:
        raise PageTypeError(f"{what}: `highlight` already says which one stands out — "
                            f"take the `tone` off {', '.join(toned)}")
    standing = highlight_tone(spec, written, highlight, what)
    drawn = []
    for index, (name, points, tone, _named) in enumerate(series):
        colour, _edge = series_colour(page, index, name, tone, (name == highlight) if highlight else None, what,
                                       standing)
        drawn.append(Series(name, tuple(point[1] for point in points), colour, xs=tuple(point[0] for point in points),
                            sizes=tuple(point[2] for point in points) if sized else ()))
    return _Points((titles[0], titles[1]), tuple(drawn), tuple(named for _n, _p, _t, named in series), grid)


def _points_written(spec: Spec, written: dict, what: str, sized: bool):
    listed = written.get("series")
    shape = "[[x, y, size], …]" if sized else "[[x, y], …]"
    if not isinstance(listed, list) or not listed:
        raise PageTypeError(f"{what}: `series` is a list of {{ name = …, points = {shape} }}, at least one")
    series = []
    for number, item in enumerate(listed, start=1):
        where = f"{what}: series {number}"
        if isinstance(item, dict) and "values" in item:
            raise PageTypeError(f"{where}: a {'bubble' if sized else 'scatter'} is drawn from `points` (= {shape}), "
                                "not from `values`")
        only_keys(item, set(POINT_SERIES_KEYS), where)
        name = str(item.get("name", "")).strip()
        if not name:
            raise PageTypeError(f"{where} has no `name` — it heads the column of numbers a person edits")
        points = item.get("points")
        if sized:
            series.append((name, _sized_points(points, where, name), read_tone(spec, item, where, "")
                           if "tone" in item else "", ()))
            continue
        if (not isinstance(points, list) or not points
                or any(not isinstance(point, list) or len(point) not in (2, 3) for point in points)):
            raise PageTypeError(f"{where} ({name}): `points` is a list of [x, y] or [x, y, \"its name\"], at least one")
        named = []
        for index, point in enumerate(points, start=1):
            label = point[2] if len(point) == 3 else ""
            if len(point) == 3 and (not isinstance(label, str) or not label.strip() or "\n" in label):
                raise PageTypeError(f"{where} ({name}), `points` {index}: the name of a point is a few words on "
                                    f"one line, not {label!r} (= leave it out for a point with no name)")
            named.append(label.strip())
        tone = read_tone(spec, item, where, "") if "tone" in item else ""
        series.append((name, tuple(
            (read_number(point[0], f"{where} ({name}), `points` {index}, x"),
             read_number(point[1], f"{where} ({name}), `points` {index}, y"))
            for index, point in enumerate(points, start=1)), tone, tuple(named)))
    return series


def _sized_points(points, where: str, name: str) -> tuple[tuple[float, float, float], ...]:
    """The points of a bubble series: [x, y, size] each, the size above 0 (= it is the area of the bubble)."""
    if (not isinstance(points, list) or not points
            or any(not isinstance(point, list) or len(point) != 3 for point in points)):
        raise PageTypeError(f"{where} ({name}): `points` is a list of [x, y, size], at least one — a bubble has no "
                            "name beside it, and the legend names the series")
    found = []
    for index, point in enumerate(points, start=1):
        x, y, size = (read_number(value, f"{where} ({name}), `points` {index}, {part}")
                      for value, part in zip(point, ("x", "y", "size")))
        if size <= 0:
            raise PageTypeError(f"{where} ({name}), `points` {index}: the size is {size:g}, and a bubble's size is "
                                "above 0 (= its area)")
        found.append((x, y, size))
    return tuple(found)


def _points_from_file(spec: Spec, name, what: str):
    """The points of a scatter, read from a CSV among the assets.

    1 列目が x、2 列目からが系列の y。1 行目は系列の名前 (= 左上のマスは読まない)。空のマスは
    「その系列は、この x に点を持たない」。
    """
    if not isinstance(name, str) or Path(name).suffix.lower() != ".csv":
        raise PageTypeError(f"{what}: `data` is the name of a CSV file among the assets, not {name!r}")
    with Path(spec.asset(name)).open(encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.reader(handle) if any(cell.strip() for cell in row)]
    if len(rows) < 2 or len(rows[0]) < 2:
        raise PageTypeError(f"{what}: {name} needs a first row naming the series and a first column of x, "
                            "with each series' y beside it")
    names = [cell.strip() for cell in rows[0][1:]]
    if any(not cell for cell in names):
        raise PageTypeError(f"{what}: {name}, row 1 names every series — one of the names is empty")

    def number(cell: str, row: int, column: int) -> float:
        return read_cell(cell, f"{what}: {name}, row {row}, column {column}")

    points: list[list[tuple[float, float]]] = [[] for _name in names]
    for row_number, row in enumerate(rows[1:], start=2):
        if len(row) != len(rows[0]):
            raise PageTypeError(f"{what}: {name}, row {row_number} has {len(row)} cells and the first row has "
                                f"{len(rows[0])} — an x, then a y (or nothing) for each series")
        x = number(row[0], row_number, 1)
        for column, cell in enumerate(row[1:], start=2):
            if cell.strip():
                points[column - 2].append((x, number(cell, row_number, column)))
    empty = [series for series, found in zip(names, points) if not found]
    if empty:
        raise PageTypeError(f"{what}: {name} gives {', '.join(empty)} no point at all")
    return [(series, tuple(found), "", ("",) * len(found)) for series, found in zip(names, points)]


#: 名前を付けた点のグラフが、軸の端に取る余白 (= 点の範囲に対する割合。端の点の言葉が軸の外へ出ないように)
ROOM = 0.08


def _axis_of(values: list[float]) -> Linear:
    """Where an axis runs from and to, and the step of its ticks: the numbers with a little room round them."""
    low, high = min(values), max(values)
    span = (high - low) or abs(high) or 1.0
    low, high = low - span * ROOM, high + span * ROOM
    step = nice_step(high - low)
    return Linear(round(math.floor(round(low / step, 9)) * step, 10), round(math.ceil(round(high / step, 9)) * step, 10),
                  step)


def hold_plane(page: Page, rect: Rect, points: _Points, what: str) -> Plane:
    """Where the plot of a scatter with named points is held, and what both axes run over.

    点の横に言葉を置くには、点の位置を知る必要がある ― 描く範囲と軸を道具が決めて書き出す (= 注記と同じ)。
    描く範囲の外 (= 軸の名前と数字、凡例) の場所は、ここで除く。
    """
    theme, s = page.theme, page.theme.spacing
    line, pad = theme.line_height(), s.gap_s
    x_axis = _axis_of([x for series in points.series for x in series.xs])
    y_axis = _axis_of([y for series in points.series for y in series.values])
    ticks = [y_axis.low + y_axis.step * index for index in range(round((y_axis.high - y_axis.low) / y_axis.step) + 1)]
    below = line + pad if len(points.series) > 1 else 0
    left = rect.left + pad + line + pad + max(theme.width(f"{tick:g}") for tick in ticks) + pad
    top, right = rect.top + max(pad, line // 2), rect.right - pad
    bottom = rect.bottom - below - 2 * (line + pad) - pad
    if right - left <= 0 or bottom - top <= 0:
        raise PageFullError(f"{what}: the chart has no room left for its plot beside its axes and its names — "
                            "give it more room")
    return Plane(((left - rect.left) / rect.width, (top - rect.top) / rect.height,
                  (right - left) / rect.width, (bottom - top) / rect.height), x_axis, y_axis)


def label_points(series: tuple[Series, ...], points: _Points, plane: Plane, page: Page, rect: Rect,
              what: str) -> tuple[Series, ...]:
    """Each named point gets its name and its numbers beside it: to the right, or to the left at the chart's edge.

    **言葉どうしが重なるなら止まる** (= 縮めない、ずらさない)。言葉の場所は点の位置から計算し、軸の端と
    描く範囲は上の `hold_plane` が決めたもの。
    """
    theme, s = page.theme, page.theme.spacing
    small = theme.type.caption                         # 点の名前は、本文より小さな字
    line = theme.line_height(small)
    fx, fy, fw, fh = plane.inner
    inner = Rect(round(rect.left + fx * rect.width), round(rect.top + fy * rect.height),
                 round(fw * rect.width), round(fh * rect.height))
    reach = s.bar_pad_y + pt(MARK) // 2                # 点の真ん中から、言葉までの間
    places = (decimal_places(x for one in series for x in one.xs), decimal_places(y for one in series for y in one.values))
    placed, found = [], []
    for one, names in zip(series, points.names):
        labels = []
        for index, (name, x, y) in enumerate(zip(names, one.xs, one.values)):
            if not name:
                continue
            text = f"{name}\n({x:,.{places[0]}f}, {y:,.{places[1]}f})"
            wide, tall = max(theme.width(part, small) for part in text.split("\n")), 2 * line
            middle_x = inner.left + inner.width * plane.x.place(x)
            middle_y = inner.bottom - inner.height * plane.y.place(y)
            right = Rect(round(middle_x + reach), round(middle_y - tall / 2), wide, tall)
            left = Rect(round(middle_x - reach - wide), right.top, wide, tall)
            for words, toward_left in ((right, False), (left, True)):
                if rect.contains(words):
                    break
            else:
                raise PageFullError(f"{what}: the words of {name!r} do not fit beside its point — fewer words, "
                                    "or more room")
            placed.append((name, words))
            labels.append(Label(index, text, toward_left, small))
        found.append(replace(one, labels=tuple(labels), mark=MARK))
    for number, (name, words) in enumerate(placed):
        for other, there in placed[number + 1:]:
            apart = Rect(words.left - s.gap_s // 2, words.top, words.width + s.gap_s, words.height)
            if apart.overlaps(there):
                raise PageFullError(
                    f"{what}: the words of {name!r} and {other!r} would print over each other — "
                    "fewer points named; they are not moved apart")
    return tuple(found)
