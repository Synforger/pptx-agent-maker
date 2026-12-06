"""Bars, columns, lines, stacked columns and waterfalls: what the manifest wrote, read; and the series, drawn.

Called by `place_chart` for every kind but `scatter` and `strip`.
"""

from __future__ import annotations

import math
from dataclasses import replace
from decimal import Decimal

from ....geometry import Rect, pt
from ....parts.elements import Series
from ....parts.page import Page, PageFullError
from ...core.read import Spec, only_keys
from ...core.registry import PageTypeError
from .numbers import (highlight_tone, plain_number, read_file, read_number, read_written, series_colour,
                      standing_colour, value_format)
from .plan import Plan
from .pointing import read_callouts, read_notes

#: グラフの種類。`bar` は横棒、`column` は縦棒、`stacked` は積み上げた縦棒、`waterfall` は滝グラフ、
#: `scatter` は点 (= 2 つの量の関係)、`strip` は行ごとの点の列 (= 1 件 1 点を、対数の軸に並べる)
KINDS = ("bar", "column", "line", "stacked", "waterfall", "scatter", "strip")
#: 知らないキーを書いた時に、グラフが絵や文を持たないことと、それを置ける所を言う文
CHART_HINT = (" A chart draws its numbers and its `callouts` and holds nothing else: a card, a picture or words go in "
              "cells beside it, or in a `panel` that holds the chart with them.")
#: グラフが読むキー
KEYS = ("kind", "categories", "series", "data", "highlight", "highlight_tone", "unit", "labels", "totals", "callouts", "x", "y",
        "scale", "bare", "notes", "axis", "ticks", "legend")
#: 値の軸を対数にできる種類 (= 棒は、軸のいちばん小さい目盛りから立つ)
LOG = ("bar", "column")
#: 数字も値の軸も持たない小さな棒 (= `bare`) が書ける種類
BARE = ("bar", "column")
#: `bare` と一緒に書けないキー (= 数字と値の軸に付くもの、どちらも `bare` は出さない)
BARE_NOT = ("labels", "unit", "scale", "callouts", "axis", "ticks")
#: 値の軸の範囲が読むキー (= 下限・上限・目盛りの間)
SCALE_KEYS = ("from", "to", "step")
#: 目盛りの数の上限 (= これより細かい目盛りの線は、地の模様になって読めない)
MOST_TICKS = 20


def read_plan(spec: Spec, written, what: str) -> Plan:
    only_keys(written, set(KEYS), what, CHART_HINT)
    kind = written.get("kind")
    if kind not in KINDS:
        raise PageTypeError(f"{what}: `kind` is one of {', '.join(KINDS)}, not {kind!r}")
    titles = tuple(_axis_name(written, axis, what) for axis in ("x", "y"))
    if "data" in written:
        if "categories" in written or "series" in written:
            raise PageTypeError(f"{what}: the numbers come from `data` or from `categories` and `series`, "
                                "not from both")
        categories, series = read_file(spec, written["data"], what)
    else:
        categories, series = read_written(spec, written, what)
    if len(set(categories)) != len(categories):
        raise PageTypeError(f"{what}: a category is written twice — each has a name of its own")
    names = [name for name, _values, _tone in series]
    if len(set(names)) != len(names):
        raise PageTypeError(f"{what}: a series is written twice — each has a name of its own")

    highlight = written.get("highlight", "")
    if not isinstance(highlight, str):
        raise PageTypeError(f"{what}: `highlight` is the name of one series or one category, not {highlight!r}")
    unit = written.get("unit", "")
    if not isinstance(unit, str) or '"' in unit:
        raise PageTypeError(f"{what}: `unit` is a few characters written after each number "
                            f"(= with no double quote), not {unit!r}")
    labels = written.get("labels", True)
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
    callouts = read_callouts(written.get("callouts"), kind, categories, names, what)
    notes = read_notes(written.get("notes"), kind, categories, what)
    plan = Plan(kind, tuple(categories), tuple(series), highlight, unit, labels and not bare,
                 tuple(str(name) for name in totals), callouts, bare=bare, notes=notes,
                 highlight_tone=highlight_tone(spec, written, highlight, what), titles=titles, legend=legend)
    if "axis" in written or "ticks" in written:
        return replace(plan, scale=_log_scale(written, plan, what), log=True)
    if "scale" not in written:
        return plan
    return replace(plan, scale=_scale(written["scale"], plan, what))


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


def _scale(written, plan: Plan, what: str) -> tuple[float, float, float]:
    """The value axis as written: where it starts and ends, and the step of its ticks.

    ⚠ **範囲の外の値は止める。**軸の外へ出た棒は枠で切れ、切れたことは絵から分からない。
    ⚠ **積み上げは 0 から**、**滝グラフと注記付きのグラフは書けない** ― 積み上げは下の段が 0 から立つ前提で
    読まれ、滝グラフは見えない土台の上に立ち、注記付きのグラフは言葉を点に合わせるために軸を自分で決める。
    """
    where = f"{what}: `scale`"
    if not isinstance(written, dict):
        raise PageTypeError(f"{where} is {{ from = …, to = …, step = … }} (= where the value axis starts and "
                            f"ends, and the step of its ticks), not {written!r}")
    only_keys(written, set(SCALE_KEYS), where)
    missing = [key for key in SCALE_KEYS if key not in written]
    if missing:
        raise PageTypeError(f"{where} needs {', '.join(f'`{key}`' for key in missing)} — "
                            "{ from = 1, to = 5, step = 1 } is a scale of five")
    low, high, step = (read_number(written[key], f"{where} `{key}`") for key in SCALE_KEYS)
    if plan.kind == "waterfall":
        raise PageTypeError(f"{where}: a waterfall stands on bars that are not drawn, and the axis follows them — "
                            "it takes no scale")
    _keeps_its_axis(plan, where, "scale")
    if not low < high:
        raise PageTypeError(f"{where}: `from` ({low}) is below `to` ({high})")
    ticks = (high - low) / step if step > 0 else 0
    if step <= 0 or abs(ticks - round(ticks)) > 1e-9 or round(ticks) > MOST_TICKS:
        raise PageTypeError(f"{where}: `step` ({step}) divides {low} to {high} into whole steps, "
                            f"at most {MOST_TICKS} of them")
    if plan.kind == "stacked" and low > 0:
        raise PageTypeError(f"{where}: a stacked column is read from 0 — its lowest part would be cut off at {low}")
    if plan.kind == "stacked":
        reach = [(sum(min(values[i], 0) for _n, values, _t in plan.series),
                  sum(max(values[i], 0) for _n, values, _t in plan.series)) for i in range(len(plan.categories))]
        outside = [plan.categories[i] for i, (down, up) in enumerate(reach) if down < low or up > high]
    else:
        outside = [f"{plan.categories[i]} ({name})" if len(plan.series) > 1 else plan.categories[i]
                   for name, values, _tone in plan.series for i, value in enumerate(values)
                   if not low <= value <= high]
    if outside:
        raise PageTypeError(f"{where}: {', '.join(outside)} fall outside {low} to {high} — a bar past the axis "
                            "is cut off where it ends, and nothing shows it was")
    return low, high, step


def _keeps_its_axis(plan: Plan, where: str, owner: str) -> None:
    """Stop a chart whose callouts or notes work out the axis, when it also says the axis (= `owner` is the key that does)."""
    if plan.callouts:
        raise PageTypeError(f"{where}: a chart with callouts works out its own axis to put the words over the "
                            f"points — take the callouts or the {owner} off")
    if plan.notes:
        raise PageTypeError(f"{where}: a chart with notes works out its own axis to put the notes beside the "
                            f"bars — take the notes or the {owner} off")


def _log_scale(written: dict, plan: Plan, what: str) -> tuple[float, float, float]:
    """The value axis of bars on a log axis: from the first tick to the last, a tick at every power of ten.

    ⚠ **対数の軸に 0 は無い。**棒は軸のいちばん小さい目盛りから立ち、範囲の外の値と 0 以下の値は止める
    (= 軸の外へ出た棒は枠で切れ、切れたことは絵から分からない)。
    ⚠ **値は 1 以上で、最小の目盛りより上** (= 1 より小さい値は、単位を小さくして書く。描く側は、1 より小さい値の
    棒の数字を軸の側に置き、項目の名前に重ねた)。最小の目盛りと同じ値の棒は長さ 0 で見えない。目盛りは 1 より
    小さい所から始めてよい (= 最小の値が 1 なら 0.1 から始めて、値 1 の棒に長さを持たせる)。
    """
    where = f"{what}: `axis = \"log\"`"
    said_log(written, what, "a chart with `axis` or `ticks`")
    if plan.kind not in LOG:
        raise PageTypeError(f"{where} is for bars and columns ({', '.join(LOG)}), and this is a {plan.kind}")
    if "scale" in written:
        raise PageTypeError(f"{where}: `ticks` already says where the value axis starts and ends — "
                            "take the `scale` off")
    _keeps_its_axis(plan, where, "`axis`")
    ticks = read_ticks(written.get("ticks"), what)
    found = [(f"{category} ({name}) is {value:g}" if len(plan.series) > 1 else f"{category} is {value:g}", value)
             for name, series, _tone in plan.series for category, value in zip(plan.categories, series)]
    outside = [(said, value) for said, value in found if not (value >= 1 and ticks[0] < value <= ticks[-1])]
    if outside:
        raise PageTypeError(
            f"{where}: {', '.join(said for said, _value in outside)} — the bars of this axis take values of 1 or more, "
            f"above its first tick ({ticks[0]:g}) and up to its last ({ticks[-1]:g}). A bar past the axis is cut off "
            "where it ends, a bar equal to the first tick has no length, and a log axis has no 0"
            + (". Write the numbers below 1 in a smaller unit (= seconds as ms) so the smallest is 1 or more"
               if any(value < 1 for _said, value in outside) else "")
            + (f". Start `ticks` a power of ten lower (= [{ticks[0] / 10:g}, {ticks[0]:g}, …]) so a bar of "
               f"{ticks[0]:g} has a length"
               if any(value == ticks[0] >= 1 for _said, value in outside) else ""))
    return ticks[0], ticks[-1], 10


def said_log(written: dict, what: str, owner: str) -> None:
    """Stop a chart that has not said its axis is a log one (= what a strip and a bar chart on a log axis both read)."""
    if written.get("axis") != "log":
        raise PageTypeError(f"{what}: {owner} says what its axis is — `axis = \"log\"` (= a tick at every power "
                            f"of ten), not {written.get('axis')!r}")


def read_ticks(written, what: str) -> tuple[float, ...]:
    """The ticks of a log axis: every power of ten from the first to the last, which are the ends of the axis.

    ⚠ **対数の軸が目盛りを打てるのは 10 の累乗だけ** (= PowerPoint の対数の軸は、底の累乗ごとに線を引く)。
    1・3・10 のような目盛りは書けない。
    """
    if not isinstance(written, list) or len(written) < 2:
        raise PageTypeError(f"{what}: `ticks` is the powers of ten the axis marks, from the smallest to the largest — "
                            "[1, 10, 100], as many as it needs")
    ticks = [read_number(tick, f"{what}: `ticks`") for tick in written]
    powers = [round(math.log10(tick)) if tick > 0 else None for tick in ticks]
    if (any(power is None or abs(10.0 ** power - tick) > 1e-9 * tick for power, tick in zip(powers, ticks))
            or any(after - before != 1 for before, after in zip(powers, powers[1:]))):
        raise PageTypeError(f"{what}: `ticks` is every power of ten from the smallest to the largest "
                            f"(= [1, 10, 100]), not {written!r} — a log axis marks no other number")
    return tuple(ticks)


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

    number_format = value_format(plan) if plan.labels else ""
    drawn = []
    for index, (name, values, tone) in enumerate(plan.series):
        colour, edge = series_colour(page, index, name, tone,
                                      (name == one_series) if plan.highlight else None, what, plan.highlight_tone)
        stacked = plan.kind == "stacked"
        drawn.append(Series(
            name, values, colour,
            points=((one_category, standing_colour(page, plan.highlight_tone)),) if one_category is not None else (),
            number_format=number_format,
            # 段の中に置く数字は、その段の地の上で読める方の色。段の境は紙の色の細い線で切る
            label_colour=palette.words_on(colour, page.theme.type.body) if stacked else "",
            outline=edge or (palette.paper if stacked else "")))
    return tuple(drawn), len(drawn) > 1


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
        return {"number_format": value_format(plan, sign) if plan.labels else "",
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
        plot = rect.height - 2 * pad - below - (0 if plan.labels else line + s.gap_s)
        slot = plot / len(plan.categories)
        if slot < line:
            raise PageFullError(f"{what}: each of the {len(plan.categories)} bars has {max(slot, 0) / pt(1):.0f} pt, "
                                f"and its name needs {line / pt(1):.0f} — more room, or fewer bars")
        return
    if plan.labels and plan.kind in ("column", "line"):
        plot = rect.height - max(pad, line // 2) - (line + s.gap_s) - below
        if plot <= 0 or (line + s.bar_pad_y) * 2 >= plot:
            raise PageFullError(f"{what}: the numbers on the bars would take half the plot — more room, or "
                                "`labels = false`")
