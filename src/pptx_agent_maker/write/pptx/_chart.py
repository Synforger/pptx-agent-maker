"""The charts of a page: bars, lines, areas, pies, scatters, bubbles and radars, written through python-pptx's `add_chart`.

Called by `_deck.add_page`.
"""

from __future__ import annotations

from pptx.chart.data import BubbleChartData, CategoryChartData, XyChartData
from pptx.enum.chart import (XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION, XL_MARKER_STYLE,
                             XL_TICK_LABEL_POSITION, XL_TICK_MARK)
from pptx.enum.dml import MSO_LINE
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn
from pptx.util import Emu, Pt

from ...layout.parts.elements import Chart, Fill, Series, Text
from ...layout.parts.scales import Scale
from ...layout.tokens import Theme
from ..combined import banded, combine, primary
from ._chart_series import add_error_bars, add_trendline
from ._shapes import _colour, _fill
from ._words import _text

#: 点のグラフの点の差し渡し (= pt。本文の字の半分ほど ― 数十個並んでも重なりが読める大きさ)
POINT = 7
#: 白抜きの印の縁の太さ (= 線の太さの倍率)
RING = 1.5
#: 描き方 → 書き出すグラフの種類と、値の数字を置く所 (= 棒の外の端 / 点の上 / 段の真ん中)。⚠ 面と
#: ドーナツは数字の置き場を書けない (= 書くと PowerPoint が修復を言う)。None は書かない
CHART = {
    "bar": (XL_CHART_TYPE.BAR_CLUSTERED, XL_LABEL_POSITION.OUTSIDE_END),
    "column": (XL_CHART_TYPE.COLUMN_CLUSTERED, XL_LABEL_POSITION.OUTSIDE_END),
    "line": (XL_CHART_TYPE.LINE_MARKERS, XL_LABEL_POSITION.ABOVE),
    "area": (XL_CHART_TYPE.AREA, None),
    "stacked_area": (XL_CHART_TYPE.AREA_STACKED, None),
    "stacked": (XL_CHART_TYPE.COLUMN_STACKED, XL_LABEL_POSITION.CENTER),
    "pie": (XL_CHART_TYPE.PIE, XL_LABEL_POSITION.BEST_FIT),
    "donut": (XL_CHART_TYPE.DOUGHNUT, None),
    "histogram": (XL_CHART_TYPE.COLUMN_CLUSTERED, XL_LABEL_POSITION.OUTSIDE_END),
    "radar": (XL_CHART_TYPE.RADAR_MARKERS, None),
}
#: 100% に揃えて積む描き方 → 書き出すグラフの種類 (= `percent`。軸は 0 から 100% で、数字は書いた値のまま)
PERCENT = {"stacked": XL_CHART_TYPE.COLUMN_STACKED_100, "stacked_area": XL_CHART_TYPE.AREA_STACKED_100}
#: 100% の積みの値の軸の数字の書式
PERCENT_FORMAT = "0%"
#: 度数の棒の間 (= 棒の幅に対する百分率。0 で棒どうしが接する。区間は続いているので、間を空けない)
HISTOGRAM_GAP = 0
#: 泡の大きさの倍率 (= 百分率。既定の 100 は、いちばん大きい泡が描く範囲の 1/4 を取り、数個の泡が重なる)
BUBBLE_SCALE = 50
#: 泡の塗りの濃さ (= 百分率。重なった泡が両方読める)
BUBBLE_OPACITY = 70
#: 円の切れ目のうち、名前と割合を切れ目の中に置く物の割合の下限 (= これより細い切れ目には字が入らないので外に置く)
INSIDE_SHARE = 0.1
#: 線で描く系列の描き方 (= 色は線と点の印に塗る)
LINED = ("line",)
#: 面で描く描き方
AREAS = ("area", "stacked_area")


def _chart(slide, element: Chart, theme: Theme) -> None:
    """A chart with its numbers inside the deck (= PowerPoint's "Edit Data" opens them).

    ⚠ **題を自分で消す。**系列が 1 つのグラフに、PowerPoint は系列の名前を題として出す。何のグラフかは
    頁の題が言っている。

    ⚠ **負の値で色を反転させない。**既定のままだと、負の棒は地の色が抜けて白くなる。

    ⚠ **負の値を持つグラフは、項目の名前を軸の外側の端に置く** (= 描く範囲の下端か左端。0 の線は項目の軸の
    線のまま引く)。既定の置き場は値の軸の 0 の所で、負の棒と、その先に付く数字が名前に重なった。

    軸の名前は、横の軸が `x_title`、縦の軸が `y_title` (= 横棒は値の軸が横)。値の数字を棒に付けて値の軸を隠す
    グラフでも、値の軸に名前が在れば、軸を目盛りの字なしで残して名前だけを出す (= 何の数かは数字だけでは読めない)。
    """
    if element.plot == "scatter":
        _scatter(slide, element, theme)
        return
    if element.plot == "bubble":
        _bubble(slide, element, theme)
        return
    if element.plot == "radar":
        _radar(slide, element, theme)
        return
    if element.plot in ("pie", "donut"):
        _pie(slide, element, theme)
        return
    kind = PERCENT[element.plot] if element.percent else CHART[element.plot][0]
    data = CategoryChartData()
    data.categories = list(element.categories)
    for series in element.series:
        data.add_series(series.name, series.values)
    # ⚠ **注記を持つグラフは、注記と 1 つのグループにまとめる。**別々の図形のままだと、人が PowerPoint で
    # グラフを動かしたとき、言葉と線が元の場所に置き去りになる
    holder = slide.shapes.add_group_shape() if element.callouts else slide
    frame = element.frame or element.rect
    chart = holder.shapes.add_chart(kind, Emu(frame.left), Emu(frame.top),
                                    Emu(frame.width), Emu(frame.height), data).chart
    second = (combine(chart, element, data) if any(series.kind or series.y2 for series in element.series)
              else None)
    _dress(chart, element, theme)

    # 目盛りの線は引かない。値の数字を棒に付けたグラフは、値の軸も出さない (= 同じ数を 2 度見せない)。
    # 範囲を書いたグラフ (= `scale`) だけは、軸と、目盛りごとの薄い線を出す (= 読み手が範囲の中の位置を測る。下)
    across, up = ((primary(chart), chart.category_axis) if element.plot == "bar"
                  else (chart.category_axis, primary(chart)))
    # ⚠ 軸の物は呼ぶたびに作り直されるので、物どうしでなく軸の XML の要素どうしで比べる
    named = element.x_title if across._element is primary(chart)._element else element.y_title
    primary(chart).has_major_gridlines = False
    primary(chart).visible = element.axis or bool(named)
    if named and not element.axis:
        primary(chart).tick_label_position = XL_TICK_LABEL_POSITION.NONE
    primary(chart).major_tick_mark = XL_TICK_MARK.NONE
    primary(chart).format.line.fill.background()
    chart.category_axis.major_tick_mark = XL_TICK_MARK.NONE
    chart.category_axis.format.line.color.rgb = _colour(element.line)
    if any(value < 0 for series in element.series for value in series.values if value is not None):
        chart.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.LOW
    for axis, name in ((across, element.x_title), (up, element.y_title)):
        if name:
            _name_axis(axis, name, element, theme)
    if second is not None:
        _second_axis(second, element, theme)
    if element.plot in AREAS and any(series.number_format for series in element.series):
        # ⚠ 数字を付けた面は、項目を区間の真ん中に置く (= 既定は枠の端に置き、両端の数字が枠で切れる)
        primary(chart)._element.find(qn("c:crossBetween")).set("val", "between")
    if element.percent:
        # ⚠ 面の 100% は、書式を書かないと軸が 0〜1 の小数で出る (= 縦棒は python-pptx が書く)
        primary(chart).tick_labels.number_format = PERCENT_FORMAT
        primary(chart).tick_labels.number_format_is_linked = False
    if element.plot == "histogram":
        chart.plots[0].gap_width = HISTOGRAM_GAP
    if element.plot == "bar":
        # 横棒は最初の項目を上に置く (= 表と同じ読み順。既定は下から積む)。項目の並びを逆にすると
        # 値の軸が上へ回るので、いちばん下の項目の側 (= 逆にした後の端) で交わらせて下に戻す
        chart.category_axis.reverse_order = True
        # ⚠ python-pptx の項目の軸には、この設定の口が無い (= 代入しても黙って何も起きない)。
        # 値の軸の側に「項目の軸のいちばん端で交わる」と直に書く
        primary(chart)._element.find(qn("c:crosses")).set("val", "max")
    if element.scale is not None:
        _scaled(primary(chart), chart.category_axis, element.scale)
        primary(chart).has_major_gridlines = True
        grid = primary(chart).major_gridlines.format.line
        grid.color.rgb = _colour(element.line)
        grid.width = Emu(theme.spacing.hairline)
    elif element.bands is not None:
        banded(chart, second, element.bands)
    elif not element.axis and element.pinned is None:
        _zero_end(chart, element)
    if element.pinned:
        _pin(chart, element)
    if element.aligned:
        # 表の列に揃えたグラフ: 項目の名前は表が持つので出さない。項目は区間の真ん中に置く (= 描く範囲を項目の数で
        # 等分した区間の中心が、表の値の列の中心。折れ線の既定は区間の境に点を置く)
        chart.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.NONE
        _between(primary(chart)._element)
    _words(holder, element, theme)

    for drawn in (drawn for plot in chart.plots for drawn in plot.series):
        series = element.series[drawn.index]
        if series.target:
            _reference_line(drawn, series, theme)
            continue
        if (series.kind or element.plot) in LINED:
            drawn.smooth = False
            drawn.format.line.color.rgb = _colour(series.colour)
            drawn.format.line.width = Emu(theme.spacing.strong_line)
            drawn.marker.style = XL_MARKER_STYLE.CIRCLE
            _solid(drawn.marker.format, series.colour)
            for index, colour in series.points:
                _solid(drawn.points[index].marker.format, colour)
        else:
            if hasattr(drawn, "invert_if_negative"):
                drawn.invert_if_negative = False
            _solid(drawn.format, series.colour, series.outline, theme)
            for index, colour in series.points:
                _solid(drawn.points[index].format, colour, series.outline, theme)
        if series.number_format:
            labels = drawn.data_labels
            labels.show_value = True
            labels.number_format = series.number_format
            where = _label_place(series, element)
            if where is not None:
                labels.position = where
            if series.label_colour:
                labels.font.color.rgb = _colour(series.label_colour)
            if element.scale is not None:
                _inside_the_end(drawn, series, element, theme)
            if element.plot in AREAS:
                _chip(labels._element, theme)
        _marks(drawn, series, element)


def _reference_line(drawn, series: Series, theme: Theme) -> None:
    """Draw a target as a thin dashed line with no marks (= a series of one value, named in the legend).

    ⚠ **目標の線は系列として書く** (= 値は表に入り、PowerPoint の「データの編集」で直せる)。線は項目の真ん中から真ん中
    までで、枠の端までは伸びない。
    """
    drawn.smooth = False
    drawn.marker.style = XL_MARKER_STYLE.NONE
    drawn.format.line.color.rgb = _colour(series.colour)
    drawn.format.line.width = Emu(theme.spacing.hairline * 3 // 2)
    drawn.format.line.dash_style = MSO_LINE.DASH


def _label_place(series: Series, element: Chart):
    """Where a series' numbers go: the chart's place for its kind, moved off the error bars when the series has them.

    ⚠ **誤差棒を持つ系列の数字は、棒の先の外に置かない** (= 誤差棒の線と数字が重なる)。棒は棒の根もとの内側 (= 誤差棒は棒の先に付く。地の上で
    読める色は、道具が系列に書く)、折れ線は点の右。
    """
    plot = series.kind or element.plot
    if series.error and plot in ("bar", "column"):
        return XL_LABEL_POSITION.INSIDE_BASE
    if series.error and plot == "line":
        return XL_LABEL_POSITION.RIGHT
    return CHART[plot][1]


def _marks(drawn, series: Series, element: Chart) -> None:
    """Add what python-pptx has no door for to a drawn series: its error bars, and its trendline.

    誤差棒は本文の色 (= 系列の色と見分ける)。近似線は系列の色の破線。
    """
    plot = series.kind or element.plot
    if series.error:
        add_error_bars(drawn._element, series.error, element.colour, plot=plot)
    if series.trend:
        add_trendline(drawn._element, series.trend, series.colour or element.colour)


def _words(holder, element: Chart, theme: Theme) -> None:
    """The words a chart carries (= what points at a point, what is said beside a name), and the thin line to the point."""
    for callout in element.callouts:
        if callout.line is not None:
            _fill(holder, Fill("callout", callout.line, element.colour), theme)
        _text(holder, Text("label", callout.words, callout.text, callout.size or element.size,
                           callout.colour or element.colour, align=callout.align), theme)


def _zero_end(chart, element: Chart) -> None:
    """Hold 0 at the end of a hidden value axis, so the bars stand in the ratio of their numbers.

    ⚠ **値の軸を隠したグラフは、軸の端を描く側の自動に任せない。**近い値ばかりのグラフ (= 75 / 75 / 67) で、
    描く側 (= LibreOffice、PowerPoint も Excel と同じ決め方) は下限を 0 より上に取り、67 の棒が 75 の棒の
    半分以下の高さに見えた。軸が隠れているので、読み手は下限が 0 でないことに気づけない。値が全部 0 以上なら
    下限を、全部 0 以下なら上限を 0 に置く (= 正と負が混ざるグラフは、自動でも 0 をまたぐ)。
    """
    values = [value for series in element.series if not series.y2 for value in series.values if value is not None]
    if values and min(values) >= 0:
        primary(chart).minimum_scale = 0
    elif values and max(values) <= 0:
        primary(chart).maximum_scale = 0


def _chip(labels, theme: Theme) -> None:
    """Lay the numbers of an area on a small ground of the paper (= in the words' own colour).

    ⚠ **面の数字は置き場を書けない** (= `c:dLblPos` を書くと PowerPoint が修復を言う)。描く側は数字を点の真下の面の中に
    置き、両端の点では数字の半分が面の外の紙に出る。地を敷けば、面の上でも紙の上でも同じ色で読める。並びは
    `c:numFmt` の後、字 (`c:txPr`) か、それが無ければ見せる物の設定 (`c:showLegendKey`) の前。
    """
    ground = parse_xml(f'<c:spPr {nsdecls("c", "a")}><a:solidFill><a:srgbClr val="{theme.palette.paper}"/>'
                       "</a:solidFill></c:spPr>")
    next(child for child in labels if child.tag in (qn("c:txPr"), qn("c:dLblPos"), qn("c:showLegendKey"))
         ).addprevious(ground)


def _second_axis(axis, element: Chart, theme: Theme) -> None:
    """The second value axis, on the right: its name, and its numbers even when the series carry theirs.

    ⚠ **第 2 の軸は、値の数字を付けたグラフでも目盛りの数字を出す** (= 2 つの尺度を目で分ける。左の軸は今の
    決まりのまま)。軸の線と目盛りの印は引かない (= 左の値の軸と同じ)。載るのは折れ線だけなので、端は描く側が決める。
    """
    axis.visible = True
    axis.has_major_gridlines = False
    axis.major_tick_mark = XL_TICK_MARK.NONE
    axis.format.line.fill.background()
    _name_axis(axis, element.y2_title, element, theme)


def _pie(slide, element: Chart, theme: Theme) -> None:
    """A pie or a donut: one series, each slice in its colour, its name and its share beside it, no legend.

    軸を持たない (= 棒と折れ線の道は軸を触るので、点のグラフと同じに道を分ける)。
    ⚠ **ドーナツは数字の置き場を書けない** (= `c:dLblPos` を書くと PowerPoint が修復を言う)。名前と割合は輪の上に
    付くので、字の色は切れ目ごとに、その地の上で読める方にする。円は、系列の数字の置き場は描く側に任せ (= `bestFit`)、
    切れ目ごとに、全体の `INSIDE_SHARE` 以上の切れ目は中 (= 地の上で読める色)、それより細い切れ目は外 (= 本文の色)
    に置く (= 描く側に任せると、中か外かが決まらず字の色を決められない)。
    """
    kind, where = CHART[element.plot]
    data = CategoryChartData()
    data.categories = list(element.categories)
    (series,) = element.series
    data.add_series(series.name, series.values)
    frame = element.frame or element.rect
    chart = slide.shapes.add_chart(kind, Emu(frame.left), Emu(frame.top),
                                   Emu(frame.width), Emu(frame.height), data).chart
    _dress(chart, element, theme)
    drawn = chart.plots[0].series[0]
    labels = drawn.data_labels
    labels.show_value = False
    labels.show_category_name = True
    labels.show_percentage = True
    labels.number_format = series.number_format
    labels.number_format_is_linked = False
    if where is not None:
        labels.position = where
    _two_lines(labels._element)
    whole = sum(value for value in series.values if value)
    for index, colour in series.points:
        _solid(drawn.points[index].format, colour, series.outline, theme)
        # 字を切れ目の上に置く時は、その地の上で読める方の色。円の小さな切れ目は外に置き、字は本文の色
        inside = where is None or (series.values[index] or 0) >= whole * INSIDE_SHARE
        label = drawn.points[index].data_label
        label.font.size = Pt(element.size)
        label.font.name = theme.type.family
        label.font.color.rgb = _colour(theme.palette.words_on(colour, element.size) if inside else element.colour)
        if where is not None:
            label.position = XL_LABEL_POSITION.CENTER if inside else XL_LABEL_POSITION.OUTSIDE_END
        # ⚠ 点ごとの数字は、系列の数字の設定を継がない (= python-pptx の雛形は値を出し、名前と割合を出さない)
        found = label._get_or_add_dLbl()
        for tag, said in (("c:showVal", "0"), ("c:showCatName", "1"), ("c:showPercent", "1")):
            found.find(qn(tag)).set("val", said)
        found.find(qn("c:spPr")).addprevious(
            found.makeelement(qn("c:numFmt"), {"formatCode": series.number_format, "sourceLinked": "0"}))
        _two_lines(found)


def _two_lines(labels) -> None:
    """Put a slice's name and its share on two lines (= the separator unsaid is a comma, on one line).

    区切りは `c:showBubbleSize` の後に置く (= 並びが決まっている)。
    """
    separator = labels.makeelement(qn("c:separator"), {})
    separator.text = "\n"
    labels.find(qn("c:showBubbleSize")).addnext(separator)


def _dress(chart, element: Chart, theme: Theme) -> None:
    """What every chart shares: no title of its own, the page's type, the legend under the plot."""
    chart.has_title = False
    chart.font.size = Pt(element.size)
    chart.font.name = theme.type.family
    chart.font.color.rgb = _colour(element.colour)
    chart.has_legend = element.legend
    if element.legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False


def _scatter(slide, element: Chart, theme: Theme) -> None:
    """A chart of points: each series its marks, no line between them, both axes named.

    点のグラフは、軸が 2 本とも値の軸 (= 項目を持たない)。読むのは軸からなので、軸は 2 本とも出し、
    それぞれに名前を書く。目盛りの線は引かない (= ほかのグラフと同じ。`grid` を言ったグラフを除く)。
    名前を付けた点は、点の横にその字を置く。描く範囲を道具が決めたグラフ (= `plane`) は、それを書き出す。
    """
    data = XyChartData()
    for series in element.series:
        drawn = data.add_series(series.name)
        for x, y in zip(series.xs, series.values):
            drawn.add_data_point(x, y)
    # ⚠ **行ごとの言葉を持つグラフは、言葉と 1 つのグループにまとめる** (= 注記と同じ。別々のままだと、人が
    # グラフを動かしたとき、言葉が元の場所に置き去りになる)
    holder = slide if not element.callouts else slide.shapes.add_group_shape()
    frame = element.rect
    chart = holder.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER, Emu(frame.left), Emu(frame.top),
                                    Emu(frame.width), Emu(frame.height), data).chart
    _dress(chart, element, theme)
    _point_axes(chart, element, theme)
    # 縦の軸を出さないグラフ (= 行を並べるグラフ。縦は行の番号で、読み手に見せる数ではない)
    if not element.axis:
        chart.value_axis.visible = False
    if element.plane:
        _plane(chart, element)
    _words(holder, element, theme)
    # 点の間に線は引かれない (= この種類のグラフを、python-pptx は線なしで書き出す)
    for drawn, series in zip(chart.plots[0].series, element.series):
        drawn.marker.style = XL_MARKER_STYLE.CIRCLE
        drawn.marker.size = round(series.mark) or POINT
        if series.outline:
            # 縁のある印 (= 色が空なら白抜き。縁は点より太く引く)
            _solid(drawn.marker.format, series.colour, series.outline, theme)
            drawn.marker.format.line.width = Emu(round(theme.spacing.hairline * RING))
        else:
            _solid(drawn.marker.format, series.colour)
        for label in series.labels:
            _name_point(drawn.points[label.index].data_label, label, element, theme)


def _point_axes(chart, element: Chart, theme: Theme) -> None:
    """Dress both axes of a chart of points (= a scatter or a bubble chart): thin lines, no tick marks, each named."""
    for axis, name in ((chart.category_axis, element.x_title), (chart.value_axis, element.y_title)):
        axis.has_major_gridlines = bool(element.grid)
        if element.grid:
            lines = axis.major_gridlines.format.line
            lines.color.rgb = _colour(element.grid)
            lines.width = Emu(theme.spacing.hairline)
        axis.major_tick_mark = XL_TICK_MARK.NONE
        axis.format.line.color.rgb = _colour(element.line)
        if name:
            _name_axis(axis, name, element, theme)


def _bubble(slide, element: Chart, theme: Theme) -> None:
    """A chart of bubbles: a scatter whose points are circles, the area of each its size, translucent where they overlap.

    軸の飾りは点のグラフと同じ (= 2 本とも値の軸で、名前を持つ)。泡は重なっても両方が読めるように透かし、大きさの
    倍率は `BUBBLE_SCALE` (= 既定の大きさでは、数個の泡が互いに隠れる)。
    """
    data = BubbleChartData()
    for series in element.series:
        drawn = data.add_series(series.name)
        for x, y, size in zip(series.xs, series.values, series.sizes):
            drawn.add_data_point(x, y, size)
    frame = element.rect
    chart = slide.shapes.add_chart(XL_CHART_TYPE.BUBBLE, Emu(frame.left), Emu(frame.top),
                                   Emu(frame.width), Emu(frame.height), data).chart
    _dress(chart, element, theme)
    _point_axes(chart, element, theme)
    chart.plots[0].bubble_scale = BUBBLE_SCALE
    for drawn, series in zip(chart.plots[0].series, element.series):
        _solid(drawn.format, series.colour, series.colour, theme)
        # ⚠ 透かしは塗りの色の中に書く (= python-pptx に口が無い)
        drawn._element.find(qn("c:spPr")).find(qn("a:solidFill")).find(qn("a:srgbClr")).append(
            parse_xml(f'<a:alpha {nsdecls("a")} val="{BUBBLE_OPACITY * 1000}"/>'))


def _radar(slide, element: Chart, theme: Theme) -> None:
    """A radar: one spoke for each category, rings for the value axis, a line with marks for each series.

    ⚠ **輪は値の軸の目盛りの線** (= 外すと、軸が見えず、線の位置が何の値か読めない)。値の軸は常に出し、輪は区切りの
    線の色の細い線。値が全部 0 以上なら、中心を 0 にする (= 範囲を書いた `scale` を除く。描く側の自動は、中心を
    いちばん小さい値の近くに置き、形が実際より膨らむ)。点ごとの数字は、書いた時だけ付ける (= 置き場を書けない種類)。
    """
    data = CategoryChartData()
    data.categories = list(element.categories)
    for series in element.series:
        data.add_series(series.name, series.values)
    frame = element.frame or element.rect
    chart = slide.shapes.add_chart(CHART["radar"][0], Emu(frame.left), Emu(frame.top),
                                   Emu(frame.width), Emu(frame.height), data).chart
    _dress(chart, element, theme)
    axis = chart.value_axis
    axis.has_major_gridlines = True
    rings = axis.major_gridlines.format.line
    rings.color.rgb = _colour(element.line)
    rings.width = Emu(theme.spacing.hairline)
    axis.major_tick_mark = XL_TICK_MARK.NONE
    axis.format.line.color.rgb = _colour(element.line)
    chart.category_axis.format.line.color.rgb = _colour(element.line)
    if element.scale is not None:
        _scaled(axis, None, element.scale)
    elif all(value is None or value >= 0 for series in element.series for value in series.values):
        axis.minimum_scale = 0
    for drawn in chart.plots[0].series:
        series = element.series[drawn.index]
        drawn.format.line.color.rgb = _colour(series.colour)
        drawn.format.line.width = Emu(theme.spacing.strong_line)
        drawn.marker.style = XL_MARKER_STYLE.CIRCLE
        _solid(drawn.marker.format, series.colour)
        if series.number_format:
            labels = drawn.data_labels
            labels.show_value = True
            labels.number_format = series.number_format
            labels.number_format_is_linked = False


def _name_axis(axis, name: str, element: Chart, theme: Theme) -> None:
    """Write an axis's name beside it, in the chart's type and colour, not bold (= the words a chart already carries)."""
    axis.has_title = True
    words = axis.axis_title.text_frame
    words.text = name
    for run in words.paragraphs[0].runs:
        run.font.size = Pt(element.size)
        run.font.bold = False
        run.font.name = theme.type.family
        run.font.color.rgb = _colour(element.colour)


def _name_point(data_label, label, element: Chart, theme: Theme) -> None:
    """Set one point's words beside it (= its own text, not the number the chart would print)."""
    frame = data_label.text_frame
    # ⚠ 折り返さない (= 点の横の言葉は、道具が測った幅で置いた。描く側の折り返しに任せると、言葉が縦に伸びて隣に乗る)
    frame.word_wrap = False
    for number, line in enumerate(label.text.split("\n")):
        paragraph = frame.paragraphs[0] if number == 0 else frame.add_paragraph()
        run = paragraph.add_run()
        run.text = line
        run.font.size = Pt(label.size or element.size)
        run.font.name = theme.type.family
        run.font.color.rgb = _colour(element.colour)
    data_label.position = XL_LABEL_POSITION.LEFT if label.left else XL_LABEL_POSITION.RIGHT


def _plane(chart, element: Chart) -> None:
    """Hold the plot of a chart of points where the page worked it out: its area, and both axes.

    横の軸を対数にするのは、軸の `c:scaling` の頭に底を書くこと (= python-pptx に口が無い)。対数の軸の
    目盛りの間は、底の倍数 (= 10 なら 10 の累乗ごと)。
    """
    plane = element.plane
    _hold(chart, plane.inner)
    _scaled(chart.category_axis, None, plane.x)
    _scaled(chart.value_axis, None, plane.y)
    if plane.down:
        chart.value_axis.reverse_order = True


def _scaled(axis, cross, scale: Scale) -> None:
    """Write a scale onto the axis it is: its two ends and the step of its ticks, its base, where `cross` meets it, its numbers' format.

    横の軸を対数にするのは、軸の `c:scaling` の頭に底を書くこと (= python-pptx に口が無い)。対数の軸の目盛りの間は、
    底の倍数 (= 10 なら 10 の累乗ごと)。
    ⚠ **対数の軸に 0 は無い。**項目の軸が値の軸と交わる所の既定 (= `autoZero`) は、対数では 1 (= 10 の 0 乗) の
    所で、軸が 1 以上から始まれば、軸のいちばん小さい値と同じ ― 棒はそこから立つ。1 より小さい値から始まる軸だけ、
    既定だと 1 から下へ垂れるので、最小で交わると書く (= 項目の軸の `c:crosses` が「この軸が、値の軸のどこで
    交わるか」を言う)。⚠ 交わる所を書くと、LibreOffice は 1 より小さい値の棒の数字を軸の側に置く (= 値は組む所が
    1 以上に限るので、書いてよいのは 1 より小さい目盛りの軸だけ)。1 より小さい目盛りは、書式を決めると小数が 0 に丸まるので、そのまま出す。
    `cross` は、この軸と交わる軸 (= 棒のグラフの項目の軸)。点のグラフは交わる所を書かないので、None を渡す。
    """
    axis.minimum_scale = scale.low
    axis.maximum_scale = scale.high
    axis.major_unit = scale.step
    if scale.base:
        scaling = axis._element.find(qn("c:scaling"))
        scaling.insert(0, scaling.makeelement(qn("c:logBase"), {"val": str(scale.base)}))
    if cross is not None and scale.cross_low():
        cross._element.find(qn("c:crosses")).set("val", "min")
    if scale.number_format():
        axis.tick_labels.number_format = scale.number_format()
        axis.tick_labels.number_format_is_linked = False


def _inside_the_end(drawn, series: Series, element: Chart, theme: Theme) -> None:
    """Put the number of a bar the scale asks to inside its end, in the colour that reads on the bar (= the rest stay at the end).

    ⚠ **対数の軸の 1 (= log が 0) の棒の数字は、LibreOffice が棒の端でなく軸の側に置き**、項目の名前に重なる。
    その点だけ、数字を棒の端の内側 (= 長さは 1 桁ぶんある) に、点ごとの位置で書く。棒の中の字は、棒の色の上で
    読める色にする (= 1 の棒がほかの点と別の色の時 (`highlight`) は、その点の色)。
    """
    bars = dict(series.points)
    for index, value in enumerate(series.values):
        if value is None or not element.scale.inside(value):
            continue
        label = drawn.points[index].data_label
        label.position = XL_LABEL_POSITION.INSIDE_END
        label.font.size = Pt(element.size)
        label.font.name = theme.type.family
        label.font.color.rgb = _colour(theme.palette.words_on(bars.get(index, series.colour), element.size))
        found = label._get_or_add_dLbl()
        # 書式は、点の枠 (`c:spPr`) と字 (`c:txPr`) より前に置く (= 並びが決まっている)
        next(child for child in found if child.tag in (qn("c:spPr"), qn("c:txPr"))).addprevious(
            found.makeelement(qn("c:numFmt"), {"formatCode": series.number_format, "sourceLinked": "0"}))


def _hold(chart, inner: tuple[float, float, float, float]) -> None:
    """Write where the plot sits: `c:plotArea`'s first child, as fractions of the chart's frame."""
    area = chart._chartSpace.chart.plotArea
    layout = area.makeelement(qn("c:layout"), {})
    manual = layout.makeelement(qn("c:manualLayout"), {})
    layout.append(manual)
    for tag, value in (("layoutTarget", "inner"), ("xMode", "edge"), ("yMode", "edge"),
                       *zip(("x", "y", "w", "h"), (f"{part:.6f}" for part in inner))):
        manual.append(manual.makeelement(qn(f"c:{tag}"), {"val": value}))
    for existing in area.findall(qn("c:layout")):
        area.remove(existing)
    area.insert(0, layout)


def _pin(chart, element: Chart) -> None:
    """Hold the plot where the page worked it out: its area inside the frame, and the value axis.

    描く範囲は `c:plotArea` の頭に、枠に対する比で書く (= `inner`: 軸の字や凡例を含まない、棒や線の入る
    矩形そのもの)。値の軸は端から端と目盛りの間を書く。
    """
    pinned = element.pinned
    _hold(chart, pinned.inner)
    primary(chart).minimum_scale = pinned.low
    primary(chart).maximum_scale = pinned.high
    primary(chart).major_unit = pinned.step
    if element.plot != "line":
        # ⚠ python-pptx は、既定と同じ値 (= 150) を数字を省いて書く。棒の位置はこの値から計算したので、
        # 読む側の既定に任せず数字で書く
        chart.plots[0].gap_width = pinned.gap
        chart.plots[0]._element.find(qn("c:gapWidth")).set("val", str(pinned.gap))


def _between(axis) -> None:
    """Write `c:crossBetween val="between"` on a value axis (= the categories stand in the middle of their stretch).

    ⚠ **縦棒の値の軸には、python-pptx がこの要素を書かない。**並びは決まっている (= 交わる所 `c:crosses` の後、
    目盛りの間 `c:majorUnit` の前)。並びを違えた file を PowerPoint は修復しようとする。
    """
    found = axis.find(qn("c:crossBetween"))
    if found is None:
        found = axis.makeelement(qn("c:crossBetween"), {})
        after = next(axis.find(qn(tag)) for tag in ("c:crosses", "c:crossesAt", "c:crossAx")
                     if axis.find(qn(tag)) is not None)
        after.addnext(found)
    found.set("val", "between")


def _solid(format, colour: str, outline: str = "", theme: Theme | None = None) -> None:
    """Paint a series, a point or a marker one colour (= or not at all), with or without an edge."""
    if colour:
        format.fill.solid()
        format.fill.fore_color.rgb = _colour(colour)
    else:
        format.fill.background()
    if outline and theme is not None:
        format.line.color.rgb = _colour(outline)
        format.line.width = Emu(theme.spacing.hairline)
    elif theme is not None:
        format.line.fill.background()
    else:
        format.line.color.rgb = _colour(colour)
