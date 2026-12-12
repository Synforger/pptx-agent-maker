"""What a chart of categories can carry on its bars and lines: 100% stacking, error bars, trendlines, a target line.

Called by `bars.read_plan`, which asks this file to read the keys that say them: the chart's `percent` and `target`, and
a series' `error` and `trend`. It reads and checks only; `plain` turns the result into series, and `write/pptx/` draws them.
"""

from __future__ import annotations

from decimal import Decimal

from ....parts.scales import Scale
from ...core.registry import PageTypeError
from .numbers import read_number
from .plan import Target

#: 100% の積みが読める種類 (= 積み上げの縦棒と積んだ面。滝グラフは見えない台の上に立つので積めない)
PERCENT_KINDS = ("stacked", "stacked_area")
#: 誤差棒を付けられる種類 (= 値が 1 つの点として立つ種類。積んだ段と面の誤差棒は、どの高さの話か決まらない)
ERROR_KINDS = ("bar", "column", "line")
#: 近似線を引ける種類 (= 項目が左から右へ並ぶ種類。横棒の近似線は縦に倒れて読めない)
TREND_KINDS = ("column", "line")
#: 目標の線を引ける種類 (= 値の軸が縦の種類。積み上げは、柱の合計に対する線になる)
TARGET_KINDS = ("column", "line", "area", "stacked_area", "stacked")
#: 書ける近似線の名前 → 書き出す `c:trendlineType`
TRENDS = {"linear": "linear", "exponential": "exp", "logarithmic": "log", "polynomial": "poly", "power": "power",
          "moving_average": "movingAvg"}
#: 目標の線が読むキー
TARGET_KEYS = ("value", "name")
#: 100% の積みと一緒に書けないキー (= どれも、値の軸が 0 から 100% で固定なので意味が決まらない)
PERCENT_NOT = ("scale", "axis", "ticks", "callouts", "target")
#: 目標の線と一緒に書けないキー (= どれも、値の軸の範囲を決めるか、系列を別の軸へ移す。目標の線も同じ軸に載る)
TARGET_NOT = ("callouts", "y2")


def read_percent(written: dict, kind: str, what: str) -> bool:
    """Whether the stacked chart is scaled to 100% (= each column fills the axis, and shows the share of each part).

    ⚠ **100% の積みは、値の軸を必ず出す** (= 数字は書いた値のまま、棒の長さは割合。軸が無いと、数字と長さの
    食い違いが読み手に説明されない)。
    """
    if "percent" not in written:
        return False
    percent = written["percent"]
    if not isinstance(percent, bool):
        raise PageTypeError(f"{what}: `percent` is true or false, not {percent!r}")
    if not percent:
        return False
    if kind not in PERCENT_KINDS:
        raise PageTypeError(f"{what}: `percent` scales a stacked chart to 100% ({', '.join(PERCENT_KINDS)}), "
                            f"and this is a {kind}")
    said = [key for key in PERCENT_NOT if key in written]
    if said:
        raise PageTypeError(f"{what}: a 100% chart's axis runs 0 to 100% by itself, and "
                            f"{', '.join(f'`{key}`' for key in said)} speaks of another — take one or the other off")
    return True


def read_targets(written: dict, kind: str, unit: str, what: str) -> tuple[Target, ...]:
    """The target lines as written: one number, or a list of { value, name }; each is a line across the value axis.

    名前を書かない線は、値を名前にする (= 凡例に出る。単位があれば付く)。
    """
    if "target" not in written:
        return ()
    if kind not in TARGET_KINDS:
        raise PageTypeError(f"{what}: `target` draws a line across an upright value axis ({', '.join(TARGET_KINDS)}), "
                            f"and this is a {kind}")
    said = [key for key in TARGET_NOT if key in written]
    if said:
        raise PageTypeError(f"{what}: `target` is a line on the one value axis, and "
                            f"{', '.join(f'`{key}`' for key in said)} says another — take one or the other off")
    listed = written["target"]
    if not isinstance(listed, list):
        listed = [listed]
    if not listed:
        raise PageTypeError(f"{what}: `target` is a number, or a list of {{ value = …, name = … }}, at least one")
    found = []
    for number, item in enumerate(listed, start=1):
        where = f"{what}: target {number}"
        if isinstance(item, dict):
            unknown = sorted(set(item) - set(TARGET_KEYS))
            if unknown or "value" not in item:
                raise PageTypeError(f"{where} is {{ value = …, name = … }} (= `value` is needed), not {item!r}")
            value = read_number(item["value"], f"{where}, `value`")
            name = item.get("name", "")
            if not isinstance(name, str) or (name and not name.strip()):
                raise PageTypeError(f"{where}: `name` is the words the legend gives the line, not {name!r}")
        else:
            value, name = read_number(item, where), ""
        found.append(Target(value, name.strip() or f"{_printed(value)}{unit}"))
    names = [target.name for target in found]
    if len(set(names)) != len(names):
        raise PageTypeError(f"{what}: two target lines have the same name — each has a name of its own")
    return tuple(found)


def check_targets(targets: tuple[Target, ...], scale: Scale | None, what: str) -> None:
    """Refuse a target line the value axis would cut off (= a line past the axis is not drawn, and nothing shows it)."""
    if scale is None:
        return
    outside = [target.name for target in targets if not scale.low <= target.value <= scale.high]
    if outside:
        raise PageTypeError(f"{what}: the target {', '.join(outside)} falls outside {scale.low:g} to {scale.high:g} — "
                            "a line past the axis is not drawn")


def read_marks(written: dict, kind: str, count: int, what: str) -> tuple[tuple[tuple[float, ...], ...], tuple[str, ...]]:
    """(each series' error bars, each series' trendline) as written; each is empty when no series writes one.

    `error` は、全部の点の ± に 1 つの数か、点ごとの数の並び (= 項目と同じ数)。`trend` は `TRENDS` の名前。
    ⚠ **CSV (`data`) には誤差棒と近似線を書く所が無い。**manifest に系列を書く。
    """
    listed = written.get("series") if isinstance(written.get("series"), list) else []
    said = [item for item in listed if isinstance(item, dict) and ("error" in item or "trend" in item)]
    if not said:
        return (), ()
    if "data" in written:
        raise PageTypeError(f"{what}: the numbers come from `data`, and a CSV has no place to say a series' `error` "
                            "or `trend` — write the series in the manifest (= `categories` and `series`)")
    errors, trends = [], []
    for number, item in enumerate(listed, start=1):
        where = f"{what}: series {number} ({item.get('name', '')})"
        errors.append(_read_error(item["error"], kind, count, where) if "error" in item else ())
        trends.append(_read_trend(item["trend"], kind, where) if "trend" in item else "")
    return (tuple(errors) if any(errors) else ()), (tuple(trends) if any(trends) else ())


def _read_error(written, kind: str, count: int, where: str) -> tuple[float, ...]:
    if kind not in ERROR_KINDS:
        raise PageTypeError(f"{where}: `error` puts error bars on bars and points ({', '.join(ERROR_KINDS)}), and "
                            f"this is a {kind}")
    values = written if isinstance(written, list) else [written]
    if len(values) not in (1, count):
        raise PageTypeError(f"{where}: `error` is one number for every point, or one for each of the {count} "
                            f"categories, not {len(values)} numbers")
    errors = tuple(read_number(value, f"{where}, `error`") for value in values)
    if any(error < 0 for error in errors):
        raise PageTypeError(f"{where}: `error` is how far each bar reaches either way, and not below 0")
    return errors


def _read_trend(written, kind: str, where: str) -> str:
    if kind not in TREND_KINDS:
        raise PageTypeError(f"{where}: `trend` draws a line through the points, left to right "
                            f"({', '.join(TREND_KINDS)}), and this is a {kind}")
    if written not in TRENDS:
        raise PageTypeError(f"{where}: `trend` is one of {', '.join(TRENDS)}, not {written!r}")
    return TRENDS[written]


def _printed(value: float) -> str:
    """A number as it was written: no exponent, no trailing zero (= 80, 12.5)."""
    return format(Decimal(str(value)).normalize(), "f")
