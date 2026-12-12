"""Split a chart python-pptx wrote one way into groups drawn another way, and add the second value axis they stand on.

誰が呼ぶか: `pptx._chart` (= 系列が自分の描き方か第 2 の軸を持つグラフだけ、書き出した直後で、見た目を整える前)。

python-pptx は 1 つのグラフを 1 つの描き方でしか書けない (= 棒と折れ線の組み合わせと第 2 の軸の口が無い)。ここは
全部の系列を元の描き方で書かせた後、違う描き方か第 2 の軸の系列を、その描き方の群 (= `c:barChart`・`c:lineChart`)
へ移す:

* 移す先の群は、python-pptx が同じ数でその描き方に書いた XML から取る (= 群と系列の子の並びを自分で組まない)。
  系列が指す埋め込みの表の番地は、同じ数から書いたので元と同じ ― 表は 1 つのまま、全部の系列が入る
  (= PowerPoint の「データの編集」で全部直せる)
* 第 2 の軸は、元の項目の軸と値の軸の写し。項目の軸は隠し (= 項目の名前は元の軸が出す)、値の軸は右に立つ
  (= 項目の軸のいちばん端で交わる)
* 2 本の値の軸の範囲 (= `banded`) と、左の値の軸の取り方 (= `primary`) もここが持つ。`pptx._chart` も左の軸は
  `primary` で取る
"""

from __future__ import annotations

import copy

from pptx.chart.axis import ValueAxis
from pptx.chart.xmlwriter import ChartXmlWriter
from pptx.enum.chart import XL_CHART_TYPE
from pptx.oxml import parse_xml
from pptx.oxml.ns import qn

from ..layout.parts.elements import Bands, Chart

#: 系列の描き方 → python-pptx に書かせる種類 (= 移す先の群の XML の元)
GROUPS = {"column": XL_CHART_TYPE.COLUMN_CLUSTERED, "line": XL_CHART_TYPE.LINE_MARKERS}
#: 負の目盛りの数字を出さない書式 (= 正; 負; 0 の 3 つの区切りのうち、負を空に)
NO_NEGATIVE = "General;;0"
#: 第 2 の項目の軸と値の軸の番号 (= 元の 2 本の番号と重ならない、ほかでは使わない数)
SECOND_AXES = ("2094734552", "2094734553")


def combine(chart, element: Chart, data) -> ValueAxis | None:
    """Move each series drawn another way, or on the second axis, into its group; the second value axis, or None.

    `data` は書き出した数 (= python-pptx の `CategoryChartData`)。群は元の群の場所に、棒 → 折れ線の順で並べる
    (= 後の群が上に描かれるので、折れ線が棒の上に乗る。元のグラフが折れ線でも同じ)。
    """
    area = chart._chartSpace.chart.plotArea
    first = area.xCharts[0]
    place = area.index(first)
    categories, values = area.find(qn("c:catAx")), area.find(qn("c:valAx"))
    axes = {False: tuple(axis.get("val") for axis in first.findall(qn("c:axId"))), True: SECOND_AXES}
    wanted: dict[tuple[str, bool], list[int]] = {}
    for index, series in enumerate(element.series):
        wanted.setdefault((series.kind or element.plot, series.y2), []).append(index)
    area.remove(first)
    # 棒と折れ線の群は、棒 → 折れ線の順 (= 面や積み上げの元の群は、どの折れ線の群よりも先に描かれる)
    for kind, second in sorted(wanted, key=lambda group: (list(GROUPS).index(group[0]) if group[0] in GROUPS else -1,
                                                          group[1])):
        if (kind, second) == (element.plot, False):
            group = first
            for series in list(group.iter_sers()):
                if series.idx.val not in wanted[(kind, second)]:
                    group.remove(series)
        else:
            group = _group(kind, data, wanted[(kind, second)])
            for axis, number in zip(group.findall(qn("c:axId")), axes[second]):
                axis.set("val", number)
        area.insert(place, group)
        place += 1
    if not any(series.y2 for series in element.series):
        return None
    hidden, right = copy.deepcopy(categories), copy.deepcopy(values)
    _number(hidden, "c:axId", SECOND_AXES[0])
    _number(hidden, "c:crossAx", SECOND_AXES[1])
    _number(hidden, "c:delete", "1")
    _number(right, "c:axId", SECOND_AXES[1])
    _number(right, "c:crossAx", SECOND_AXES[0])
    _number(right, "c:axPos", "r")
    _number(right, "c:crosses", "max")
    for grid in right.findall(qn("c:majorGridlines")):
        right.remove(grid)
    values.addnext(hidden)
    hidden.addnext(right)
    return ValueAxis(right)


def primary(chart) -> ValueAxis:
    """The value axis on the left (= the first `c:valAx`), whether or not the chart has a second one.

    ⚠ python-pptx の `value_axis` は、値の軸が 2 本あると 2 本目を返す (= 0 から立てる設定や名前が、右の軸へ付く)。
    """
    return ValueAxis(chart._chartSpace.valAx_lst[0])


def banded(chart, second, bands: Bands) -> None:
    """Write the ranges the page worked out on both value axes (= each amount in its band; see `Bands`).

    ⚠ **第 2 の軸の下端は、値が全部 0 以上でも 0 より下になりうる** (= 折れ線を上の帯へ上げるため)。値の無い負の
    目盛りに数字を出すと、負の率が在るように読めるので、負の目盛りの数字は書式で消す。
    """
    left = primary(chart)
    left.minimum_scale, left.maximum_scale, left.major_unit = bands.low, bands.high, bands.step
    second.minimum_scale, second.maximum_scale = bands.second_low, bands.second_high
    second.major_unit = bands.second_step
    if bands.second_low < 0:
        second.tick_labels.number_format = NO_NEGATIVE
        second.tick_labels.number_format_is_linked = False


def _group(kind: str, data, kept: list[int]):
    """The group of one way of drawing, as python-pptx writes it for the same numbers, holding only the series kept."""
    written = parse_xml(ChartXmlWriter(GROUPS[kind], data).xml.encode("utf-8"))
    group = written.find(f".//{qn('c:plotArea')}").xCharts[0]
    for series in list(group.iter_sers()):
        if series.idx.val not in kept:
            group.remove(series)
    return group


def _number(axis, tag: str, value: str) -> None:
    """Set the `val` of one child of an axis (= its number, where it stands, where it crosses)."""
    axis.find(qn(tag)).set("val", value)
