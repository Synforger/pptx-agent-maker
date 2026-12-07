"""Columns and a line on one chart, and a second value axis: what each series says of how it is drawn, read and checked.

Called by `bars.read_plan`. A chart combines only to show two amounts of the same categories (= a count and a rate,
a count and its running total), and each of the two amounts has an axis with its name and its unit.
"""

from __future__ import annotations

from ...core.registry import PageTypeError

#: グラフの種類のうち、系列ごとに描き方を変えられる物 (= 縦棒と折れ線)。系列の `kind` に書けるのもこの 2 つ
MIXED = ("column", "line")
#: 系列の `on` に書ける値 (= 右の第 2 の値の軸)
SECOND = "y2"
#: 第 2 の軸に載せられる系列の描き方 (= 縦棒を 2 本の軸に載せると、棒どうしが重なる)
ON_SECOND = ("line",)
#: 第 2 の軸と一緒に書けないキー (= どれも、どちらの軸の話かが決まらない)
SECOND_NOT = ("scale", "axis", "ticks", "callouts", "notes")


def read_combined(written: dict, kind: str, what: str) -> tuple[tuple[str, ...], tuple[bool, ...], str]:
    """(each series' kind, whether each is on the second axis, the second axis's name) as written.

    どの系列も `kind` を書かなければ描き方は空 (= 全部グラフの描き方)、どの系列も `on` を書かなければ第 2 の軸は
    空。⚠ **描き方を混ぜたグラフは、第 2 の軸を持つ** (= 2 つの量を 1 本の軸で読ませない)。第 2 の軸を持つグラフは、
    2 本の軸の両方に名前を持つ (= `y` と `y2`)。
    """
    listed = written.get("series") if isinstance(written.get("series"), list) else []
    said = [item for item in listed if isinstance(item, dict) and ("kind" in item or "on" in item)]
    if not said and "y2" not in written:
        return (), (), ""
    if kind not in MIXED:
        raise PageTypeError(f"{what}: a series' `kind` and `on`, and the chart's `y2`, are for a chart of columns and "
                            f"a line ({', '.join(MIXED)}), and this is a {kind}")
    if "data" in written:
        raise PageTypeError(f"{what}: the numbers come from `data`, and a CSV has no place to say how a series is "
                            "drawn or which axis it is on — write the series in the manifest (= `categories` and "
                            "`series`)")
    kinds, seconds = [], []
    for number, item in enumerate(listed, start=1):
        where = f"{what}: series {number} ({item.get('name', '')})"
        own = item.get("kind", kind)
        if own not in MIXED:
            raise PageTypeError(f"{where}: `kind` is {' or '.join(MIXED)}, not {own!r}")
        on = item.get("on")
        if on is not None and on != SECOND:
            raise PageTypeError(f"{where}: `on` is {SECOND!r} (= drawn against the second value axis, on the right), "
                                f"not {on!r} — leave it out for the axis on the left")
        if on == SECOND and own not in ON_SECOND:
            raise PageTypeError(f"{where}: only a line goes on the second axis (= columns on two axes stand over each "
                                "other) — draw this series as a line (= `kind = \"line\"`)")
        kinds.append(own)
        seconds.append(on == SECOND)
    title = _second_name(written, any(seconds), what)
    if len(set(kinds)) > 1 and not any(seconds):
        raise PageTypeError(f"{what}: columns and a line show two amounts, and each is read on an axis of its own — "
                            f"put the line on the second axis (= `on = \"{SECOND}\"`) and name the axis in `y2`")
    if seconds and all(seconds):
        raise PageTypeError(f"{what}: every series is on the second axis — leave the first amount on the axis "
                            "on the left")
    if any(seconds):
        if not str(written.get("y", "")).strip():
            raise PageTypeError(f"{what}: a chart with two value axes names both — the left one in `y`, the right "
                                "one in `y2`, each with its unit")
        refused = [key for key in SECOND_NOT if key in written]
        if refused:
            raise PageTypeError(f"{what}: {', '.join(f'`{key}`' for key in refused)} cannot say which of the two "
                                "value axes it is for — take it off")
    return (tuple(kinds) if len(set(kinds)) > 1 or kinds[0] != kind else (),
            tuple(seconds) if any(seconds) else (), title)


def _second_name(written: dict, used: bool, what: str) -> str:
    """The name of the second value axis (= `y2`), with its unit; refused when it is missing or names no axis."""
    if "y2" not in written:
        if used:
            raise PageTypeError(f"{what}: a series is on the second axis (= `on = \"{SECOND}\"`), and the axis has no "
                                "name — write it in the chart's `y2`, with its unit (= y2 = \"率 (%)\")")
        return ""
    name = written["y2"]
    if not isinstance(name, str) or not name.strip():
        raise PageTypeError(f"{what}: `y2` is the name of the second value axis, with its unit "
                            f"(= \"率 (%)\"), not {name!r}")
    if not used:
        raise PageTypeError(f"{what}: `y2` names the second value axis, and no series is on it — "
                            f"put `on = \"{SECOND}\"` on the line it is for")
    return name.strip()
