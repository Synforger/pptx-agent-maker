"""The numbers a chart is drawn from, and how they look: reading a number or a CSV, a series' colour, the format beside a bar.

Called by `bars`, `points`, `strip` and `pointing`; it draws nothing, it only reads the manifest and the assets.
"""

from __future__ import annotations

import csv
import math
from decimal import Decimal
from pathlib import Path

from ....parts.look import TONES
from ....parts.page import Page
from ....parts.scales import Measured, Scale, ScaleError, scale_class
from ...core.read import Spec, only_keys, read_tone
from ...core.registry import PageTypeError
from .plan import Plan

#: 系列が読むキー
SERIES_KEYS = ("name", "values", "tone", "points", "kind", "on", "unit", "error", "trend")

#: `highlight` も `tone` も書かない系列の色の役、書いた順 (= 最初の系列が主役で、続きは灰の濃淡)。
#: 見分けられる灰はこの 2 つまでなので、4 つめからの系列は自分で `tone` を書く
UNSAID = ("accent", "muted", "rule")


def read_number(value, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise PageTypeError(f"{where} is {value!r} — a chart is drawn from numbers")
    return value


def read_scale(written: dict, kind: str, values: Measured, what: str, *, only: type[Scale] | None = None) -> Scale | None:
    """The value axis the manifest asks for (= the one `axis` names, or `only`), or None when it asks for none.

    A scale refuses with `ScaleError` because it stands below the page types; the page's own error says the same words.
    """
    try:
        asked = only or scale_class(written, what)
        return asked.read(written, kind, values, what) if asked else None
    except ScaleError as refused:
        raise PageTypeError(str(refused)) from None


def read_cell(cell: str, where: str):
    """A number as a CSV holds it: a whole number stays one (= it is printed without a decimal point)."""
    try:
        value = int(cell) if cell.strip().lstrip("+-").isdigit() else float(cell)
    except ValueError:
        raise PageTypeError(f"{where} is {cell!r} — a chart is drawn from numbers") from None
    return read_number(value, where)


def read_written(spec: Spec, written: dict, what: str):
    """The categories and the series, written in the manifest itself."""
    categories = written.get("categories")
    if not isinstance(categories, list) or not categories or any(not str(name).strip() for name in categories):
        raise PageTypeError(f"{what}: `categories` is the list of what the numbers are for, each with a name "
                            "(= or give `data`, a CSV among the assets)")
    categories = [str(name) for name in categories]
    listed = written.get("series")
    if not isinstance(listed, list) or not listed:
        raise PageTypeError(f"{what}: `series` is a list of {{ name = …, values = […] }}, at least one")
    series = []
    for number, item in enumerate(listed, start=1):
        where = f"{what}: series {number}"
        only_keys(item, set(SERIES_KEYS), where)
        name = str(item.get("name", "")).strip()
        if not name:
            raise PageTypeError(f"{where} has no `name` — it heads the column of numbers a person edits")
        if "points" in item:
            raise PageTypeError(f"{where} ({name}): `points` belong to a scatter — a {written.get('kind')} "
                                "has one number for each category, in `values`")
        values = item.get("values")
        if not isinstance(values, list) or len(values) != len(categories):
            raise PageTypeError(f"{where} ({name}): `values` has one number for each of the "
                                f"{len(categories)} categories")
        tone = read_tone(spec, item, where, "") if "tone" in item else ""
        series.append((name, tuple(read_number(value, f"{where} ({name}), value {index}")
                                   for index, value in enumerate(values, start=1)), tone))
    return categories, series


def read_unit(written: dict, what: str, fallback: str = "") -> str:
    """The few characters written after each number (= `unit`), or `fallback` when none is written."""
    unit = written.get("unit", fallback)
    if not isinstance(unit, str) or '"' in unit:
        raise PageTypeError(f"{what}: `unit` is a few characters written after each number "
                            f"(= with no double quote), not {unit!r}")
    return unit


def read_units(written: dict, unit: str, what: str) -> tuple[str, ...]:
    """Each series' unit (= its own `unit`, or the chart's), or empty when no series writes one."""
    listed = written.get("series") if isinstance(written.get("series"), list) else []
    if not any(isinstance(item, dict) and "unit" in item for item in listed):
        return ()
    return tuple(read_unit(item, f"{what}: series {number} ({item.get('name', '')})", unit)
                 for number, item in enumerate(listed, start=1))


def read_file(spec: Spec, name, what: str):
    """The categories and the series, read from a CSV among the assets.

    1 列目が項目、2 列目からが系列。1 行目は系列の名前 (= 左上のマスは読まない)。
    """
    if not isinstance(name, str) or Path(name).suffix.lower() != ".csv":
        raise PageTypeError(f"{what}: `data` is the name of a CSV file among the assets, not {name!r}")
    path = spec.asset(name)
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        rows = [row for row in csv.reader(handle) if any(cell.strip() for cell in row)]
    if len(rows) < 2 or len(rows[0]) < 2:
        raise PageTypeError(f"{what}: {name} needs a first row naming the series and a first column naming "
                            "the categories, with numbers in between")
    names = [cell.strip() for cell in rows[0][1:]]
    if any(not cell for cell in names):
        raise PageTypeError(f"{what}: {name}, row 1 names every series — one of the names is empty")
    categories, columns = [], [[] for _name in names]
    for number, row in enumerate(rows[1:], start=2):
        if len(row) != len(rows[0]) or not row[0].strip():
            raise PageTypeError(f"{what}: {name}, row {number} has {len(row)} cells and the first row has "
                                f"{len(rows[0])} — a category, then one number for each series")
        categories.append(row[0].strip())
        for column, cell in enumerate(row[1:], start=2):
            columns[column - 2].append(read_cell(cell, f"{what}: {name}, row {number}, column {column}"))
    return categories, [(series, tuple(values), "") for series, values in zip(names, columns)]


def series_colour(page: Page, index: int, name: str, tone: str, standing_out: bool | None,
                   what: str, standing_tone: str = "") -> tuple[str, str]:
    """(the colour, the edge) of one series, by the rule every chart shares.

    `standing_out` は、グラフが `highlight` を持つ時だけ言う (= この系列がその 1 つか)。その 1 つは
    `standing_tone` の色 (= `highlight_tone`、書かなければ差し色)。持たなければ、書いた `tone`、書かなければ
    順番で決まる色 (= 最初が主役、続きは灰の濃淡)。
    """
    palette = page.theme.palette
    if standing_out is not None:
        return (standing_colour(page, standing_tone) if standing_out else palette.muted), ""
    if tone:
        # 薄い地の系列は、箱と同じく地を濃くした色の枠を持つ (= 紙の上で棒の端が読める)
        colour, _words, edge = page.ground(tone)
        return colour, edge
    if index < len(UNSAID):
        return getattr(palette, UNSAID[index]), ""
    raise PageTypeError(
        f"{what}: series {index + 1} ({name}) has no colour of its own — past the first "
        f"{len(UNSAID)}, give each series a `tone` ({', '.join(TONES)}), or `highlight` one")


def highlight_tone(spec: Spec, written: dict, highlight: str, what: str) -> str:
    """The tone the one `highlight` names is painted in (= `highlight_tone`, the agenda's word), or empty for the accent.

    書けるのは目次の `highlight_tone` と同じ (= 道具の色の役と、案件が `[theme.grounds]` で名前を付けた地)。
    """
    if "highlight_tone" not in written:
        return ""
    if not highlight:
        raise PageTypeError(f"{what}: `highlight_tone` is the colour of the one `highlight` names, and none is named")
    return read_tone(spec, {"tone": written["highlight_tone"]}, f"{what}: `highlight_tone`", "")


def standing_colour(page: Page, tone: str) -> str:
    """The colour of the one that stands out: the ground of `tone`, or the accent when no tone is written."""
    return page.ground(tone)[0] if tone else page.theme.palette.accent


def decimal_places(values) -> int:
    """How many decimal places the numbers are written to (= the most any of them has)."""
    return max((max(-Decimal(str(value)).normalize().as_tuple().exponent, 0) for value in values), default=0)


def value_format(plan: Plan, sign: str = "", *, index: int | None = None) -> str:
    """How a value of the series `index` is printed beside its bar: thousands apart, the places written, then the unit.

    桁は同じ値の軸の系列で揃える (= 2 本の値の軸を持つグラフは、件数と率で小数の桁が違う)。単位はその系列の物。
    `index` を言わなければ、全部の系列の桁とグラフの単位。
    """
    second = plan.on_y2[index] if plan.on_y2 and index is not None else False
    places = decimal_places(value for number, (_name, values, _tone) in enumerate(plan.series)
                            if (plan.on_y2[number] if plan.on_y2 else False) == second for value in values)
    number = "#,##0" + ("." + "0" * places if places else "")
    said = plan.unit_of(index)
    unit = f'"{said}"' if said else ""
    # 符号を自分で書く書式は、正と負の両方に同じ符号を言う (= 棒の向きではなく、増えたか減ったかを書く)
    return f"{sign}{number}{unit};{sign}{number}{unit}" if sign else f"{number}{unit}"


def plain_number(value: Decimal) -> float:
    """A number worked out exactly, as the whole number or the fraction it is."""
    return int(value) if value == value.to_integral_value() else float(value)
