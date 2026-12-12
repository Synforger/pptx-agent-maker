"""A chart whose categories stand over the value columns of a table (= `align_to`): checked, and its plot held there.

縦棒か折れ線のグラフの項目を、すぐ上か下の段の表の値の列 (= 見出しの列を除く列) の中心に揃える。数字・項目の
名前・値の軸は表が持つので、グラフは出さない。描く範囲は道具が決めて書き出す: 横は値の列の左端から右端 (= 項目は
描く範囲を等分し、`crossBetween = between` で区間の真ん中に立つので、等しい幅の列の中心に来る)、縦はマスの枠から
`gap_s` だけ内側 (= 項目の名前と棒の外の数字の行を取らない。表との間に空きを残さない)。

呼ぶのは `place_chart` (= マスの `align_to` を、組み方 `cells/chart.py` が列の位置にして渡す)。
"""

from __future__ import annotations

import dataclasses

from ....geometry import Rect
from ....parts.elements import Chart, Pinned
from ....parts.page import Page, PageFullError
from ...core.read import Spec
from ...core.registry import PageTypeError
from .bars import plain, read_plan
from .pointing import GAP, tops, value_ends

#: 表の列に揃えられるグラフの種類 (= 項目が横に並ぶ物)
KINDS = ("column", "line")
#: 揃えたグラフと一緒に書けないキー (= 値の軸の名前・注記・説明・軸の範囲と形・第 2 の軸・目標の線。表が数を言う)
REFUSED = ("y", "callouts", "notes", "scale", "axis", "ticks", "y2", "target")


def place_aligned(page: Page, spec: Spec, written: object, rect: Rect, columns: list[tuple[int, int]], what: str,
                  look: dict) -> None:
    """Draw a chart in `rect` with one category over each of `columns` (= (left, width) of a table's value columns)."""
    if isinstance(written, dict):
        said = [key for key in REFUSED if key in written]
        if said:
            raise PageTypeError(f"{what}: a chart aligned to a table (= `align_to`) draws its bars alone — the table "
                                f"says the numbers and their names; take {', '.join(f'`{key}`' for key in said)} off")
        if written.get("labels") is True:
            raise PageTypeError(f"{what}: a chart aligned to a table prints no numbers on its bars — the table says "
                                "them; take `labels` off")
    plan = read_plan(spec, written, what)
    if plan.kind not in KINDS:
        raise PageTypeError(f"{what}: a {plan.kind} chart has no categories in a row to stand over a table's columns "
                            f"— `align_to` takes a {' or a '.join(KINDS)} chart")
    if plan.combined:
        raise PageTypeError(f"{what}: a chart aligned to a table draws one way on one value axis — take `kind` and "
                            "`on` off its series")
    if plan.legend or (plan.legend is None and len(plan.series) > 1):
        raise PageTypeError(f"{what}: a chart aligned to a table shows no legend — write `legend = false`, and name "
                            "the series in the table's rows")
    if len(plan.categories) != len(columns):
        raise PageTypeError(f"{what}: the chart has {len(plan.categories)} categories and the table it aligns to has "
                            f"{len(columns)} value columns — one category over each column after the first")
    left, right = columns[0][0], columns[-1][0] + columns[-1][1]
    if left < rect.left or right > rect.right:
        raise PageTypeError(f"{what}: the chart's cell runs from {rect.left} to {rect.right} EMU across, and the "
                            f"table's value columns from {left} to {right} — give the chart a cell as wide as the "
                            "table's, in the row right above or below it")
    plan = dataclasses.replace(plan, labels=False)
    series, _legend = plain(page, plan, what)
    s, line = page.theme.spacing, page.theme.line_height()
    # 項目の名前も棒の外の数字も出さないので、上下はマスの枠から `gap_s` だけ内側 (= 横の軸の名前だけは下に 1 行)
    top, bottom = rect.top + s.gap_s, rect.bottom - s.gap_s - (line + s.gap_s if plan.titles[0] else 0)
    if bottom - top <= 0:
        raise PageFullError(f"{what}: the chart has no room left for its bars under its cell's padding — give its "
                            "row more height")
    ends = tops(plan)
    low, high, step = value_ends(min(0.0, *(value for column in ends for _top, value in column)),
                                 max(0.0, *(reach for column in ends for _top, reach in column)), 0.0)
    inner = ((left - rect.left) / rect.width, (top - rect.top) / rect.height,
             (right - left) / rect.width, (bottom - top) / rect.height)
    page.chart(Chart("chart", rect, plan.kind, plan.categories, series, legend=False, axis=False,
                     pinned=Pinned(inner, low, high, step, GAP), x_title=plan.titles[0], aligned=True, **look))
