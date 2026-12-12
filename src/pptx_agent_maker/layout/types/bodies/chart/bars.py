"""Bars, columns, lines, areas, stacked areas, stacked columns and waterfalls: what the manifest wrote, read; and the series, drawn.

Called by `place_chart` for every kind but `scatter` and `strip` (= a pie and a donut are read here too, and drawn by
`slices`).
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from ....geometry import Rect, pt
from ....parts.elements import Series
from ....parts.page import Page, PageFullError
from ....parts.scales import Measured, Value
from ...core.read import Spec, only_keys
from ...core.registry import PageTypeError
from .combined import read_combined
from .drawn import DRAWN_KINDS
from .histogram import read_histogram
from .numbers import (highlight_tone, plain_number, read_file, read_scale, read_unit, read_units, read_written,
                      series_colour, standing_colour, value_format)
from .overlays import check_targets, read_marks, read_percent, read_targets
from .plan import Plan
from .pointing import read_callouts, read_notes
from .radar import UNLABELLED, check_spokes, read_radar
from .slices import SLICED, read_slices

#: グラフの種類。`bar` は横棒、`column` は縦棒、`line` は折れ線、`area` は面、`stacked_area` は積んだ面、
#: `stacked` は積み上げた縦棒、`waterfall` は滝グラフ、`pie` と `donut` は内訳の割合、`scatter` は点
#: (= 2 つの量の関係)、`strip` は行ごとの点の列 (= 1 件 1 点を、対数の軸に並べる)、`radar` は項目ごとの軸を持つ
#: 放射状のグラフ、`bubble` は大きさを持つ点、`histogram` は生の数を区間に数えた縦棒、
#: そのあとは図形で描く種類 (= `drawn/`)
KINDS = ("bar", "column", "line", "area", "stacked_area", "stacked", "waterfall", "pie", "donut", "radar", "bubble",
         "histogram", "scatter", "strip",
         *DRAWN_KINDS)
#: 知らないキーを書いた時に、グラフが絵や文を持たないことと、それを置ける所を言う文
CHART_HINT = (" A chart draws its numbers and its `callouts` and holds nothing else: a card, a picture or words go in "
              "cells beside it, or in a `panel` that holds the chart with them. Areas stacked are "
              "`kind = \"stacked_area\"`; a line goes on the second value axis with `on = \"y2\"` on its series, "
              "and `y2` names that axis.")
#: グラフが読むキー
KEYS = ("kind", "categories", "series", "data", "highlight", "highlight_tone", "unit", "labels", "totals", "callouts", "x", "y",
        "scale", "bare", "notes", "axis", "ticks", "legend", "y2", "percent", "target", "bins")
#: 数字も値の軸も持たない小さな棒 (= `bare`) が書ける種類
BARE = ("bar", "column")
#: `bare` と一緒に書けないキー (= 数字と値の軸に付くもの、どちらも `bare` は出さない)
BARE_NOT = ("labels", "unit", "scale", "callouts", "axis", "ticks")


def read_plan(spec: Spec, written, what: str) -> Plan:
    only_keys(written, set(KEYS), what, CHART_HINT)
    kind = written.get("kind")
    if kind not in KINDS:
        raise PageTypeError(f"{what}: `kind` is one of {', '.join(KINDS)}, not {kind!r}")
    if kind in SLICED:
        read_slices(written, kind, what)
    if kind == "radar":
        read_radar(written, kind, what)
    series_kinds, on_y2, y2_title = read_combined(written, kind, what)
    titles = tuple(_axis_name(written, axis, what) for axis in ("x", "y"))
    if kind == "histogram":
        categories, series = read_histogram(written, what)
    elif "data" in written:
        if "categories" in written or "series" in written:
            raise PageTypeError(f"{what}: the numbers come from `data` or from `categories` and `series`, "
                                "not from both")
        categories, series = read_file(spec, written["data"], what)
    else:
        categories, series = read_written(spec, written, what)
    if len(set(categories)) != len(categories):
        raise PageTypeError(f"{what}: a category is written twice — each has a name of its own")
    if kind == "radar":
        check_spokes(categories, what)
    names = [name for name, _values, _tone in series]
    if len(set(names)) != len(names):
        raise PageTypeError(f"{what}: a series is written twice — each has a name of its own")

    highlight = written.get("highlight", "")
    if not isinstance(highlight, str):
        raise PageTypeError(f"{what}: `highlight` is the name of one series or one category, not {highlight!r}")
    unit = read_unit(written, what)
    labels = written.get("labels", kind not in UNLABELLED)
    if not isinstance(labels, bool):
        raise PageTypeError(f"{what}: `labels` is true or false, not {labels!r}")
    bare = _bare(written, kind, what)
    legend = written.get("legend")
    if legend is not None and not isinstance(legend, bool):
        raise PageTypeError(f"{what}: `legend` is true or false, not {legend!r}")
    totals = written.get("totals", [])
    if kind != "waterfall" and "totals" in written:
        raise PageTypeError(f"{what}: `totals` belongs to a waterfall, and this is a {kind}")
    if not isinstance(totals, list) or any(str(name) not in categories for name in totals):
        raise PageTypeError(f"{what}: `totals` lists the categories that are totals (= bars that stand on "
                            f"the ground), each by its name; the categories are {', '.join(categories)}")
    errors, trends = read_marks(written, kind, len(categories), what)
    percent = read_percent(written, kind, what)
    targets = read_targets(written, kind, unit, what)
    callouts = read_callouts(written.get("callouts"), kind, categories, names, what)
    notes = read_notes(written.get("notes"), kind, categories, what)
    plan = Plan(kind, tuple(categories), tuple(series), highlight, unit, labels and not bare,
                tuple(str(name) for name in totals), callouts, bare=bare, notes=notes,
                highlight_tone=highlight_tone(spec, written, highlight, what), titles=titles, legend=legend,
                series_kinds=series_kinds, on_y2=on_y2, y2_title=y2_title,
                units=read_units(written, unit, what), percent=percent, targets=targets, errors=errors, trends=trends)
    measured = Measured(plan.categories, tuple(names),
                        tuple(Value(index, number, value) for number, (_name, numbers, _tone) in enumerate(series)
                              for index, value in enumerate(numbers)),
                        callouts=bool(callouts), notes=bool(notes))
    scale = read_scale(written, kind, measured, what)
    check_targets(targets, scale, what)
    return replace(plan, scale=scale)


def _axis_name(written: dict, axis: str, what: str) -> str:
    """The name an axis was given (= `x` across, `y` up), with its unit; empty when none was written."""
    if axis not in written:
        return ""
    name = written[axis]
    if not isinstance(name, str) or not name.strip():
        raise PageTypeError(f"{what}: `{axis}` is the name of the {'horizontal' if axis == 'x' else 'vertical'} axis, "
                            f"with its unit (= \"件数 (件)\"), not {name!r}")
    return name.strip()


def _bare(written: dict, kind: str, what: str) -> bool:
    """Whether the chart is a small one of bars alone: no numbers on them and no value axis.

    ⚠ **数字も軸も出さない棒は、0 から立つ** (= 値の軸を隠したグラフと同じ)。棒どうしの高さの比が値の比で、
    読み手は大きさを比べるだけ。数字や範囲を言うキーと一緒には書けない (= 言うことが食い違う)。
    """
    bare = written.get("bare", False)
    if not isinstance(bare, bool):
        raise PageTypeError(f"{what}: `bare` is true or false, not {bare!r}")
    if not bare:
        return False
    if kind not in BARE:
        raise PageTypeError(f"{what}: `bare` is a small chart of bars alone ({', '.join(BARE)}), and this is a {kind}")
    said = [key for key in BARE_NOT if key in written]
    if said:
        raise PageTypeError(f"{what}: `bare` shows no numbers and no value axis, and {', '.join(f'`{k}`' for k in said)} "
                            "speaks of them — take one or the other off")
    return True


def plain(page: Page, plan: Plan, what: str) -> tuple[tuple[Series, ...], bool]:
    """Bars, columns, lines and stacked columns: the series as written, each in its colour."""
    palette = page.theme.palette
    names = [name for name, _values, _tone in plan.series]
    toned = [name for name, _values, tone in plan.series if tone]
    one_series = one_category = None
    if plan.highlight:
        if toned:
            raise PageTypeError(f"{what}: `highlight` already says which one stands out — "
                                f"take the `tone` off {', '.join(toned)}")
        in_series, in_categories = plan.highlight in names, plan.highlight in plan.categories
        if in_series and in_categories:
            raise PageTypeError(f"{what}: `highlight` is {plan.highlight!r}, which names both a series and a "
                                "category — give one of them another name")
        if not in_series and not in_categories:
            raise PageTypeError(f"{what}: `highlight` is {plan.highlight!r}, which is neither a series "
                                f"({', '.join(names)}) nor a category ({', '.join(plan.categories)})")
        if in_categories and len(names) > 1:
            raise PageTypeError(f"{what}: with {len(names)} series, `highlight` names one of them "
                                f"({', '.join(names)}) — a category stands out only where there is one series")
        one_series = plan.highlight if in_series else None
        one_category = plan.categories.index(plan.highlight) if in_categories else None

    drawn = []
    for index, (name, values, tone) in enumerate(plan.series):
        colour, edge = series_colour(page, index, name, tone,
                                      (name == one_series) if plan.highlight else None, what, plan.highlight_tone)
        stacked = plan.kind in ("stacked", "stacked_area", "histogram")
        second = plan.on_y2[index] if plan.on_y2 else False
        number_format = value_format(plan, index=index) if plan.labels else ""
        drawn.append(Series(
            name, values, colour,
            points=((one_category, standing_colour(page, plan.highlight_tone)),) if one_category is not None else (),
            number_format=number_format,
            # 段の中に置く数字は、その段の地の上で読める方の色。段の境は紙の色の細い線で切る
            label_colour=(palette.words_on(colour, page.theme.type.body)
                          if plan.kind == "stacked" or _inside(plan, index) else ""),
            outline=edge or (palette.paper if stacked else ""),
            kind=plan.series_kinds[index] if plan.series_kinds else "", y2=second,
            error=plan.errors[index] if plan.errors else (), trend=plan.trends[index] if plan.trends else ""))
    drawn.extend(Series(target.name, (target.value,) * len(plan.categories), palette.ink, kind="line", target=True)
                 for target in plan.targets)
    # 近似線は凡例に出る (= 凡例が無いと、破線が何の線か読めない)
    return tuple(drawn), len(drawn) > 1 or bool(plan.trends)


def _inside(plan: Plan, index: int) -> bool:
    """Whether the numbers of the series `index` sit inside the foot of its bars (= bars with error bars keep them clear)."""
    kind = plan.series_kinds[index] if plan.series_kinds else plan.kind
    return bool(plan.errors and plan.errors[index] and kind in ("bar", "column"))


def waterfall(page: Page, plan: Plan, what: str) -> tuple[tuple[Series, ...], bool]:
    """A waterfall: each step floats where the one before it ended, on columns stacked over a hidden base.

    書くのは増減の値だけ (= 1 つの系列)。`totals` に名前を書いた項目は合計の棒で、地面から立つ ― 最初の
    項目なら出発点の値、途中や最後なら、そこまでの増減を足した値と同じでなければならない (= 食い違う
    数字を載せない)。棒を浮かせる台と、増えた・減った・合計の振り分けは道具が計算する。

    ⚠ **1 つの段が 0 をまたぐ滝グラフは描けない** (= 台は 0 の片側にしか積めない)。0 で 2 段に分ける。
    """
    palette = page.theme.palette
    if len(plan.series) != 1:
        raise PageTypeError(f"{what}: a waterfall is drawn from one series of steps, and {len(plan.series)} "
                            "are written")
    if plan.highlight or plan.series[0][2]:
        raise PageTypeError(f"{what}: a waterfall's colours say what each bar is (= up, down, a total) — "
                            "it takes no `highlight` and no `tone`")
    name, values, _tone = plan.series[0]
    base, up, down, total = [], [], [], []
    # 書かれた桁のまま足す (= 0.1 を 3 回足して 0.3 にならない足し算では、合計の照合も 0 の判定も狂う)
    running = Decimal(0)
    for index, (category, value) in enumerate(zip(plan.categories, values)):
        step = Decimal(str(value))
        if category in plan.totals:
            if index and step != running:
                raise PageTypeError(
                    f"{what}: {category!r} is written as {value:g}, and the steps before it add up to "
                    f"{float(running):g} — a total says what the steps come to")
            running = step
            base.append(None), up.append(None), down.append(None), total.append(value)
            continue
        before, running = running, running + step
        if before * running < 0:
            raise PageTypeError(
                f"{what}: the step {category!r} goes from {float(before):g} to {float(running):g}, across "
                "zero — write it as two steps that meet at zero")
        # 0 より上の段は低い方の端を台にして上へ、0 より下の段は高い方の端を台にして下へ積む
        below = before < 0 or running < 0
        foot = max(before, running) if below else min(before, running)
        base.append(plain_number(foot) if foot else None)
        tall = -abs(value) if below else abs(value)
        up.append(tall if value >= 0 else None), down.append(tall if value < 0 else None), total.append(None)

    def labelled(sign: str, colour: str) -> dict:
        return {"number_format": value_format(plan, sign, index=0) if plan.labels else "",
                "label_colour": palette.words_on(colour, page.theme.type.body)}

    return (
        Series("(base)", tuple(base)),
        Series(f"{name} +", tuple(up), palette.good, **labelled("+", palette.good)),
        Series(f"{name} -", tuple(down), palette.bad, **labelled("-", palette.bad)),
        Series(f"{name} =", tuple(total), palette.accent, **labelled("", palette.accent)),
    ), False


def readable(page: Page, plan: Plan, rect: Rect, legend: bool, what: str) -> None:
    """Stop a chart too low for its bars to be read, wherever it is placed (= a page's body or a cell inside rows).

    描く範囲は、注記の無いグラフでも同じ数え方で見積もる (= `place_pointed` の 2 と同じ。凡例と、値の軸の字の行と、横の軸の
    名前の行を除く)。
    横棒は項目ごとの帯が名前の 1 行より低ければ、名前どうしが重なる。縦のグラフは、棒の外に付く数字が描く範囲の
    半分を取れば、棒が数字の下に潰れる。どちらも縮めずに止まる (= 注記の在るグラフは `place_pointed` が同じことを言う)。
    """
    theme, s = page.theme, page.theme.spacing
    line, pad = theme.line_height(), s.gap_s
    below = (line + s.gap_s if legend else 0) + (line + s.gap_s if plan.titles[0] else 0)
    if plan.kind == "bar":
        # 値の軸の字の行は、軸を出すグラフだけが取る (= 数字を棒に付けたグラフと `bare` は出さない)
        plot = rect.height - 2 * pad - below - (0 if plan.labels or plan.bare else line + s.gap_s)
        slot = plot / len(plan.categories)
        if slot < line:
            raise PageFullError(f"{what}: each of the {len(plan.categories)} bars has {max(slot, 0) / pt(1):.0f} pt, "
                                f"and its name needs {line / pt(1):.0f} — more room, or fewer bars")
        return
    if plan.labels and plan.kind in ("column", "line", "area", "stacked_area", "histogram"):
        plot = rect.height - max(pad, line // 2) - (line + s.gap_s) - below
        if plot <= 0 or (line + s.bar_pad_y) * 2 >= plot:
            raise PageFullError(f"{what}: the numbers on the bars would take half the plot — more room, or "
                                "`labels = false`")
