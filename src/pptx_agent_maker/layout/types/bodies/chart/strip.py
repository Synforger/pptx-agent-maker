"""A strip of points (= `strip`): a row for each category, a mark for each number on a log axis.

Called by `place_chart` when `kind = "strip"`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ....geometry import Rect, pt
from ....parts.elements import Callout, Chart, Plane, Series
from ....parts.page import Page, PageFullError
from ...core.read import Spec, only_keys, read_tone
from ...core.registry import PageTypeError
from .bars import read_ticks, said_log
from .numbers import highlight_tone, read_number, series_colour
from .pointing import read_notes

#: 点の列 (= `strip`) が読むキー。行 = 項目、1 件 = 点 1 つ
STRIP_KEYS = ("kind", "categories", "series", "notes", "axis", "ticks", "median", "highlight", "highlight_tone", "legend")
#: 点の列の系列が読むキー (= `values` は項目ごとの、点の値の並び)
STRIP_SERIES_KEYS = ("name", "values", "tone")
#: 点の列の、行ごとの中央値を描く系列の名前 (= PowerPoint の表にも、この名前の列が並ぶ)
MEDIAN = "Median"
#: 点の列の印の大きさ (pt)。点どうしを重ねないための、縦のずらし幅もこれから出す
STRIP_MARK = 6
#: 中央値の輪が、点より大きい分 (pt)。奇数個の行の中央値は、ある点と同じ位置に立つ ― 同じ大きさでは点に隠れる
RING_OVER = 3


@dataclass(frozen=True)
class _Strip:
    """What a strip wrote, checked."""

    rows: tuple[str, ...]
    notes: tuple[str, ...]
    #: 横の軸の目盛り (= 10 の累乗を、小さい方から)
    ticks: tuple[float, ...]
    #: (系列の名前, 書かれた色の役, 項目ごとの点の値)
    series: tuple[tuple[str, str, tuple[tuple[float, ...], ...]], ...]
    highlight: str
    median: bool
    legend: bool | None
    #: `highlight` の 1 つを塗る色の役 (= 書かなければ空で、差し色)
    highlight_tone: str = ""


def _strip_read(spec: Spec, written: dict, what: str) -> _Strip:
    unknown = sorted(set(written) - set(STRIP_KEYS))
    if unknown:
        raise PageTypeError(f"{what}: a strip does not take {', '.join(unknown)} (= it takes "
                            f"{', '.join(STRIP_KEYS)}) — it has no numbers beside the points and no callouts")
    said_log(written, what, "a strip")
    rows = written.get("categories")
    if (not isinstance(rows, list) or not rows or any(not isinstance(row, str) or not row.strip() for row in rows)):
        raise PageTypeError(f"{what}: `categories` is the list of rows, each with its name (= a few lines, "
                            "joined by \\n)")
    rows = [row.strip() for row in rows]
    if len(set(rows)) != len(rows):
        raise PageTypeError(f"{what}: a row is written twice — each has a name of its own")
    notes = read_notes(written.get("notes"), "strip", rows, what)
    ticks = read_ticks(written.get("ticks"), what)
    listed = written.get("series")
    if not isinstance(listed, list) or not listed:
        raise PageTypeError(f"{what}: `series` is a list of {{ name = …, values = [[…], …] }}, at least one — "
                            "`values` is the list of points of each row, in the order of `categories`")
    series = []
    for number, item in enumerate(listed, start=1):
        where = f"{what}: series {number}"
        only_keys(item, set(STRIP_SERIES_KEYS), where)
        name = str(item.get("name", "")).strip()
        if not name:
            raise PageTypeError(f"{where} has no `name` — it heads the column of numbers a person edits")
        values = item.get("values")
        if not isinstance(values, list) or len(values) != len(rows) or any(not isinstance(row, list) for row in values):
            raise PageTypeError(f"{where} ({name}): `values` is one list of numbers for each of the {len(rows)} "
                                "rows (= [] for a row with no point)")
        for row, found in zip(rows, values):
            for value in found:
                read_number(value, f"{where} ({name}), row {row!r}")
                if not ticks[0] <= value <= ticks[-1]:
                    raise PageTypeError(f"{where} ({name}), row {row!r}: {value:g} falls outside the axis, "
                                        f"{ticks[0]:g} to {ticks[-1]:g} — a point past the axis is cut off")
        if not any(values):
            raise PageTypeError(f"{where} ({name}) has no point at all")
        tone = read_tone(spec, item, where, "") if "tone" in item else ""
        series.append((name, tone, tuple(tuple(found) for found in values)))
    names = [name for name, _tone, _values in series]
    if len(set(names)) != len(names) or MEDIAN in names:
        raise PageTypeError(f"{what}: a series is written twice — each has a name of its own"
                            + (f" (and {MEDIAN!r} is the name of the medians)" if MEDIAN in names else ""))
    highlight = written.get("highlight", "")
    if not isinstance(highlight, str) or (highlight and highlight not in names):
        raise PageTypeError(f"{what}: `highlight` is {highlight!r}, which is not one of the series "
                            f"({', '.join(names)})")
    toned = [name for name, tone, _values in series if tone]
    if highlight and toned:
        raise PageTypeError(f"{what}: `highlight` already says which one stands out — "
                            f"take the `tone` off {', '.join(toned)}")
    flags = {}
    for key in ("median", "legend"):
        if key in written and not isinstance(written[key], bool):
            raise PageTypeError(f"{what}: `{key}` is true or false, not {written[key]!r}")
        flags[key] = written.get(key)
    return _Strip(tuple(rows), notes, ticks, tuple(series), highlight, bool(flags["median"]), flags["legend"],
                  highlight_tone(spec, written, highlight, what))


def _middle(values: list[float]) -> float:
    """The median: the middle number, or the mean of the two in the middle."""
    ordered = sorted(values)
    half = len(ordered) // 2
    return ordered[half] if len(ordered) % 2 else (ordered[half - 1] + ordered[half]) / 2


def _swarm(across: list[float], size: float, reach: float) -> list[float]:
    """How far each mark of one row stands off the row's middle (= down is plus), so no two marks cover each other.

    `across` は点の横の位置 (EMU)、`size` は印の直径、`reach` は行の中央から離れてよい上限。左から順に、中央から
    近い順 (= 0、下、上、2 つ下 …) に、すでに置いた印と触れない最初の位置へ。どこにも置けなければ、
    いちばん離れられる位置 (= 重なりは、行が低すぎる印)。同じ入力は同じ答えになる。
    """
    steps = max(int(reach // size), 0)
    candidates = [0.0] + [sign * size * k for k in range(1, steps + 1) for sign in (1, -1)]
    placed: list[tuple[float, float]] = []
    offsets = [0.0] * len(across)
    for index in sorted(range(len(across)), key=lambda i: (across[i], i)):
        x = across[index]

        def clearance(offset: float) -> float:
            return min((math.hypot(x - other_x, offset - other) for other_x, other in placed), default=size)

        offset = next((offset for offset in candidates if clearance(offset) >= size),
                      max(candidates, key=clearance))
        placed.append((x, offset))
        offsets[index] = offset
    return offsets


def place_strip(page: Page, spec: Spec, written: dict, rect: Rect, what: str, look: dict) -> None:
    """A strip: a row for each category, a mark for each number on a log axis, the median of a row ringed.

    行の名前は点の列の左、`notes` は右に置く (= 言葉の場所は、描く範囲を道具が決めるので計算できる)。
    **1 件 = 点 1 つ**で、近い点が覆い合わないよう、行の中で縦にずらす ― ずらした高さは行の番号に足した
    数なので、PowerPoint の表の「縦」の列は、行の番号と小さなずれの和。
    """
    plan = _strip_read(spec, written, what)
    theme, palette, s = page.theme, page.theme.palette, page.theme.spacing
    line, pad, small = theme.line_height(), s.gap_s, theme.type.caption
    count = len(plan.rows)
    legend = plan.legend if plan.legend is not None else len(plan.series) + plan.median > 1

    # 1. 描く範囲 ― 左に行の名前、右に説明、上に軸の字 (= 縦の軸が上から数えるので、横の軸は上に出る)、下に凡例
    names = [row.split("\n") for row in plan.rows]
    lead = max(theme.width(part) for parts in names for part in parts)
    trail = max((theme.width(note, small) for note in plan.notes), default=0)
    left = rect.left + lead + pad
    right = rect.right - ((trail + pad) if trail else pad)
    top = rect.top + line + pad
    bottom = rect.bottom - ((line + pad) if legend else 0) - pad
    if right - left <= 0 or bottom - top <= 0:
        raise PageFullError(f"{what}: the strip has no room left for its plot beside the names of its rows — "
                            "give it more room, or say less")
    slot = (bottom - top) / count
    tallest = max(len(parts) for parts in names) * line
    if slot < tallest:
        raise PageFullError(f"{what}: each of the {count} rows has {slot / pt(1):.0f} pt, and the name of the tallest "
                            f"needs {tallest / pt(1):.0f} — more room, fewer rows, or fewer lines in a name")
    inner = Rect(left, top, right - left, bottom - top)

    # 2. 点 ― 横は値 (= 対数の軸の上の位置)、縦は行の番号に、覆い合わないためのずれを足した数
    span = math.log10(plan.ticks[-1]) - math.log10(plan.ticks[0])
    mark = pt(STRIP_MARK)

    def across(value: float) -> float:
        return inner.width * (math.log10(value) - math.log10(plan.ticks[0])) / span

    columns: list[list[float]] = [[] for _ in plan.series]
    xs: list[list[float]] = [[] for _ in plan.series]
    middles: list[tuple[float, float]] = []
    for row in range(count):
        found = [(value, index) for index, (_name, _tone, values) in enumerate(plan.series) for value in values[row]]
        offsets = _swarm([across(value) for value, _index in found], mark, slot / 2 - mark / 2)
        for (value, index), offset in zip(found, offsets):
            xs[index].append(value)
            columns[index].append(row + 1 + offset / slot)
        if found:
            middles.append((_middle([value for value, _index in found]), row + 1))

    highlight = plan.highlight
    drawn = []
    for index, (name, tone, _values) in enumerate(plan.series):
        colour, _edge = series_colour(page, index, name, tone, (name == highlight) if highlight else None, what,
                                       plan.highlight_tone)
        drawn.append(Series(name, tuple(columns[index]), colour, xs=tuple(xs[index]), mark=STRIP_MARK))
    if plan.median:
        # 白抜き (= 塗らず、縁だけ)。ほかの点の上に重なっても、下の点が輪の中に見える
        drawn.append(Series(MEDIAN, tuple(row for _value, row in middles), "",
                            xs=tuple(value for value, _row in middles), outline=palette.ink, mark=STRIP_MARK + RING_OVER))

    # 3. 行の名前 (= 左) と説明 (= 右)。行の真ん中に、中央揃え (= 縦) で
    words = []
    for row, parts in enumerate(names):
        middle = top + slot * (row + 0.5)
        height = len(parts) * line
        words.append(Callout("\n".join(parts), Rect(rect.left, round(middle - height / 2), lead, height), align="left"))
        if plan.notes[row] if plan.notes else False:
            words.append(Callout(plan.notes[row], Rect(right + pad, round(middle - theme.line_height(small) / 2), trail,
                                                       theme.line_height(small)),
                                 align="left", size=small, colour=palette.muted))

    plane = Plane(((left - rect.left) / rect.width, (top - rect.top) / rect.height,
                   inner.width / rect.width, inner.height / rect.height),
                  (plan.ticks[0], plan.ticks[-1], 10), (0.5, count + 0.5, 1), log=True, down=True,
                  x_format="#,##0" if plan.ticks[0] >= 1 else "General")
    page.chart(Chart("chart", rect, "scatter", (), tuple(drawn), legend=legend, axis=False, grid=palette.rule,
                     plane=plane, callouts=tuple(words), **look))
