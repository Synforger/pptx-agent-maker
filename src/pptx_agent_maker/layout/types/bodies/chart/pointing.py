"""What points at a point: the callouts and the notes a chart is given, and where their words and lines go.

Called by `bars` (to read them) and by `place_chart` (to place them); `points` borrows `nice_step`.
"""

from __future__ import annotations

import math
from decimal import Decimal

from ....geometry import Rect, pt
from ....parts.elements import Callout, Pinned
from ....parts.page import Page, PageFullError
from ...core.read import only_keys
from ...core.registry import PageTypeError
from .numbers import decimal_places
from .plan import Plan

#: 注記が読むキー (= どの項目の、どの系列を指して、何と言うか)
CALLOUT_KEYS = ("at", "series", "text")
#: 注記が柱 1 本を丸ごと指す種類 (= 系列を名指ししない)。積み上げの中の段を上から指すと、線が上の段と
#: その数字を突き抜ける
WHOLE = ("stacked", "waterfall")
#: 項目どうしの間 (= 棒 1 本の幅に対する百分率)。PowerPoint の既定と同じ値を、注記を持つグラフには
#: 書き出す ― 棒の位置を計算するのに、書いていない既定には頼らない
GAP = 150
#: 注記を指す点を持たない種類 (= 面は点の印を描かない)
AREAS = ("area", "stacked_area")


def read_callouts(listed, kind: str, categories: list[str], names: list[str], what: str):
    """The callouts as written: each names a category, the series when there are several, and its words."""
    if listed is None:
        return ()
    if kind in AREAS:
        raise PageTypeError(f"{what}: `callouts` point at a bar or a point, and an area has neither — "
                            "say it in the words beside the chart, or draw it as a line")
    if not isinstance(listed, list) or not listed:
        raise PageTypeError(f"{what}: `callouts` is a list of {{ at = …, text = … }}, at least one")
    found = []
    for number, item in enumerate(listed, start=1):
        where = f"{what}: callout {number}"
        only_keys(item, set(CALLOUT_KEYS), where)
        at, text = item.get("at"), item.get("text")
        if str(at) not in categories:
            raise PageTypeError(f"{where}: `at` is {at!r} — it names the category the words point at "
                                f"({', '.join(categories)})")
        if not isinstance(text, str) or not text.strip() or "\n" in text:
            raise PageTypeError(f"{where}: `text` is the few words to say, on one line")
        if kind in WHOLE and "series" in item:
            raise PageTypeError(f"{where}: a {kind} chart is pointed at one column at a time — `at` alone "
                                "says which; say which part of it in the words")
        if "series" not in item and len(names) > 1 and kind not in WHOLE:
            raise PageTypeError(f"{where}: with {len(names)} series, say which one with `series` "
                                f"({', '.join(names)})")
        if "series" in item and str(item["series"]) not in names:
            raise PageTypeError(f"{where}: `series` is {item['series']!r} — the series are {', '.join(names)}")
        point = (categories.index(str(at)), names.index(str(item["series"])) if "series" in item else 0)
        if point in [(category, series) for category, series, _text in found]:
            raise PageTypeError(f"{where}: {at!r} already has a callout — one point takes one")
        found.append((*point, text.strip()))
    return tuple(found)


def read_notes(listed, kind: str, categories: list[str], what: str) -> tuple[str, ...]:
    """The notes as written: one line of words for each category (= under a bar's name, or beside a strip's row)."""
    if listed is None:
        return ()
    if kind not in ("bar", "strip"):
        raise PageTypeError(f"{what}: `notes` are set under the names of a bar chart's categories (or beside the "
                            f"rows of a strip), and this is a {kind} — its names run along the bottom")
    if (not isinstance(listed, list) or len(listed) != len(categories)
            or any(not isinstance(note, str) or "\n" in note for note in listed)):
        raise PageTypeError(f"{what}: `notes` is one line of words for each of the {len(categories)} categories "
                            "(= \"\" for one with nothing to add)")
    return tuple(note.strip() for note in listed)


def _printed(plan: Plan, value: float, index: int) -> str:
    """A value of the series `index` as it is printed beside its bar (= the same places and unit as `value_format`)."""
    places = decimal_places(value for _name, values, _tone in plan.series for value in values)
    return f"{value:,.{places}f}{plan.unit_of(index)}"


def tops(plan: Plan) -> list[list[tuple[float, float]]]:
    """For every category and series: where its bar (or point) ends, and how far the stack reaches there.

    返すのは項目ごと・系列ごとの (その棒の先の値, その項目でいちばん遠くまで届く値)。
    """
    found = []
    if plan.kind == "waterfall":
        running = Decimal(0)
        for category, value in zip(plan.categories, plan.series[0][1]):
            before = running
            running = Decimal(str(value)) if category in plan.totals else running + Decimal(str(value))
            top = float(running) if category in plan.totals else float(max(before, running))
            found.append([(max(top, 0.0), max(top, 0.0))])
        return found
    for index in range(len(plan.categories)):
        column = [values[index] for _name, values, _tone in plan.series]
        if plan.kind == "stacked":
            reach = float(sum(max(value, 0) for value in column))      # 柱の頭 (= 正の値を積んだ先)
            found.append([(reach, reach)] * len(column))
        else:
            found.append([(value if plan.kind == "line" else max(value, 0), value) for value in column])
    return found


def nice_step(span: float) -> float:
    """A step of 1, 2 or 5 times a power of ten, about five to the span."""
    rough = span / 5
    power = 10 ** math.floor(math.log10(rough))
    return next(step * power for step in (1, 2, 5, 10) if step * power >= rough)


def upright(page: Page, frame: Rect, below: int) -> tuple[int, int]:
    """The top and the bottom of the plot of an upright chart (= columns or lines) in its `frame`.

    上は余白か字の半行の大きい方 (= 棒の外に付く数字が枠で切れない)、下は項目の名前の 1 行と、その下の `below`
    (= 凡例と横の軸の名前の行)。注記を持つグラフと、表の列に揃えたグラフ (= `aligned`) が同じ見積もりを使う。
    """
    s, line = page.theme.spacing, page.theme.line_height()
    return frame.top + max(s.gap_s, line // 2), frame.bottom - (line + s.gap_s) - below


def value_ends(low: float, high: float, share: float) -> tuple[float, float, float]:
    """The ends of the value axis and its step: the values' range, widened by `share` for the numbers past the bars.

    `share` は、いちばん遠い棒の先に付く数字が描く範囲の何割を取るか (= 数字を付けないグラフは 0)。端は目盛りの
    間の倍数に丸める。
    """
    span = (high - low) or 1.0
    high = high + span * share / (1 - share * (2 if low < 0 else 1)) if high > 0 else high
    low = low - span * share / (1 - 2 * share) if low < 0 else low
    step = nice_step(high - low)
    return math.floor(round(low / step, 9)) * step, math.ceil(round(high / step, 9)) * step, step


def place_pointed(page: Page, plan: Plan, rect: Rect, legend: bool, what: str):
    """Where the plot is held, and where each callout's words and line go.

    言葉はグラフの外に置く ― 縦のグラフは上の帯に、点の真上へ。横棒は右の帯に、棒の高さへ。線は言葉から
    点の手前 (= 棒に付いた数字の外) まで。**言葉どうしが重なるなら止まる** (= 縮めない、ずらさない)。

    点の位置は、描く範囲 (= `inner`) と値の軸の端を道具が決めるので計算できる:
    項目は描く範囲を等分し、棒は項目の幅を「系列の数 + 項目どうしの間」で割った幅で並ぶ。
    """
    theme, s = page.theme, page.theme.spacing
    line, pad = theme.line_height(), s.gap_s
    across = plan.kind == "bar"                      # 値が横に伸びるグラフ
    outside = plan.labels and plan.kind in ("bar", "column", "line")   # 数字が棒の外に付く
    ends = tops(plan)
    names = [text for _category, _series, text in plan.callouts]
    wide = [theme.width(text) for text in names]
    small = theme.type.caption                       # 名前の下の説明の大きさ

    # 1. 言葉の帯を除いた残りがグラフの枠
    if across:
        band = max(wide) + s.gap_s if wide else 0
        frame = Rect(rect.left, rect.top, rect.width - band, rect.height)
    else:
        band = line + s.gap_s
        frame = Rect(rect.left, rect.top + band, rect.width, rect.height - band)

    # 2. 枠の中の描く範囲 (= 軸の字と名前と凡例の場所を除く。横の軸の名前は下に、縦の軸の名前は左に 1 行)
    below = (line + s.gap_s if legend else 0) + (line + s.gap_s if plan.titles[0] else 0)
    beside = line + s.gap_s if plan.titles[1] else 0
    low, high = min(0.0, *(value for column in ends for _top, value in column)), \
        max(0.0, *(reach for column in ends for _top, reach in column))
    longest = max([theme.width(name) for name in plan.categories]
                  + [theme.width(note, small) for note in plan.notes], default=0)
    if across:
        left = frame.left + pad + beside + longest + s.gap_s
        top, bottom = frame.top + pad, frame.bottom - pad - below - (0 if plan.labels else line + s.gap_s)
        right = frame.right - pad
    else:
        left = frame.left + pad + beside              # 値の軸の字の幅は、目盛りが決まってから足す
        top, bottom = upright(page, frame, below)
        right = frame.right - pad
    if right - left <= 0 or bottom - top <= 0:
        raise PageFullError(f"{what}: the chart has no room left for its plot beside its callouts and its "
                            "labels — give it more room, or say less")

    # 3. 値の軸の端 ― 棒の外に付く数字のぶんを、いちばん遠い棒の先に空ける
    reach = (right - left) if across else (bottom - top)
    room = (max(theme.width(_printed(plan, value, index)) for index, (_n, values, _t) in enumerate(plan.series)
                   for value in values)
            + s.gap_s if across else line + s.bar_pad_y) if outside else 0
    share = room / reach
    if share >= 0.5:
        raise PageFullError(f"{what}: the numbers on the bars would take half the plot — more room, or "
                            "`labels = false`")
    low, high, step = value_ends(low, high, share)
    if not across and not plan.labels:
        ticks = [low + step * index for index in range(round((high - low) / step) + 1)]
        left += max(theme.width(f"{tick:,g}") for tick in ticks) + s.gap_s
        if right - left <= 0:
            raise PageFullError(f"{what}: the chart has no room left for its plot")
    inner = Rect(left, top, right - left, bottom - top)

    # 4. 点の位置
    count, members = len(plan.categories), (1 if plan.kind in (*WHOLE, "line") else len(plan.series))

    def along(category: int, series: int, extent: int) -> float:
        """How far along the category axis a bar's middle sits (= 0 at its start, `extent` at its end)."""
        slot = extent / count
        if plan.kind == "line" or members == 1:
            return slot * (category + 0.5)
        bar = slot / (members + GAP / 100)
        return slot * category + bar * (GAP / 200 + series + 0.5)

    def toward(value: float, extent: int) -> float:
        return extent * (value - low) / (high - low)

    placed = []
    for (category, series, text), width in zip(plan.callouts, wide):
        tip = ends[category][series][0]
        if across:
            x = inner.left + toward(tip, inner.width)
            y = inner.top + along(category, series, inner.height)
            clear = (theme.width(_printed(plan, plan.series[series][1][category], series)) + s.gap_s if outside
                     else 0) + s.bar_pad_y
            words = Rect(frame.right + s.gap_s, round(y - line / 2), width, line)
            start, end = round(x + clear), words.left - s.bar_pad_y
            ruler = Rect(start, round(y - s.hairline / 2), end - start, s.hairline) if end > start else None
        else:
            x = inner.left + along(category, series, inner.width)
            y = inner.bottom - toward(tip, inner.height)
            clear = (line if outside else 0) + s.bar_pad_y
            words = Rect(min(max(round(x - width / 2), rect.left), max(rect.right - width, rect.left)),
                         rect.top, width, line)
            start, end = words.bottom, round(y - clear)
            ruler = Rect(round(x - s.hairline / 2), start, s.hairline, end - start) if end > start else None
        if not rect.contains(words):
            raise PageFullError(f"{what}: the callout {text!r} does not fit beside the chart — fewer words")
        placed.append(Callout(text, words, ruler))

    for index, one in enumerate(placed):
        for other in placed[index + 1:]:
            apart = Rect(one.words.left - s.gap_s // 2, one.words.top, one.words.width + s.gap_s, one.words.height)
            if apart.overlaps(other.words):
                raise PageFullError(
                    f"{what}: the callouts {one.text!r} and {other.text!r} would print over each other — "
                    "fewer words, or one callout fewer; they are not moved apart")

    noted = _noted(page, plan, inner, small, what)

    fractions = ((inner.left - frame.left) / frame.width, (inner.top - frame.top) / frame.height,
                 inner.width / frame.width, inner.height / frame.height)
    return frame, Pinned(fractions, low, high, step, GAP), (*placed, *noted)


def _noted(page: Page, plan: Plan, inner: Rect, small: float, what: str) -> tuple[Callout, ...]:
    """Where the one line under each name of a bar chart goes: right-aligned to the axis, below the name.

    項目の名前は PowerPoint が、各項目の帯の真ん中に右寄せで置く (= 軸の字。軸から棒の手前の余白だけ離れる)。
    説明はその下の 1 行で、同じ右端に揃える。帯が名前と説明の 2 行より低ければ、次の項目の名前に乗る ― 縮めずに止まる。
    """
    if not any(plan.notes):
        return ()
    theme = page.theme
    line, height = theme.line_height(), theme.line_height(small)
    slot = inner.height / len(plan.categories)
    if slot < line + height:
        raise PageFullError(f"{what}: each of the {len(plan.categories)} bars has {slot / pt(1):.0f} pt, and its "
                            f"name and its note need {(line + height) / pt(1):.0f} — more room, fewer bars, "
                            "or no notes")
    # 箱はどれも同じ幅 (= いちばん長い説明) で、字を右へ寄せる ― 箱の左端も右端も揃う
    # (= 字の幅ちょうどの箱は、左端が数 mm ずつずれて「揃っていない」と検査に言われる)
    width = max(theme.width(note, small) for note in plan.notes)
    return tuple(
        Callout(note, Rect(round(inner.left - theme.spacing.bar_pad_y - width),
                           round(inner.top + slot * (index + 0.5) + line / 2), width, height),
                align="right", size=small, colour=theme.palette.muted)
        for index, note in enumerate(plan.notes) if note)
