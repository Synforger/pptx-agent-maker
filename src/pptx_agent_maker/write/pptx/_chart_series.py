"""What a series of a chart carries that python-pptx has no door for: error bars and a trendline, added to its XML.

Called by `_chart._chart` for a series that writes `error` or `trend` (= after python-pptx wrote the chart).

python-pptx は系列の `c:errBars` も `c:trendline` も書けない。ここは、python-pptx が書いた系列 (`c:ser`) の XML に
その 2 つの要素を足す (= `combined.py` と同じやり方。系列と埋め込みの表は python-pptx に書かせたまま)。
2 つとも、`c:ser` の中の並びが決まっている (= 点の設定 `c:dLbls` の後、項目 `c:cat` か点の x `c:xVal` の前。
近似線が先、誤差棒がその後)。並びを違えた file を PowerPoint は修復しようとする。
"""

from __future__ import annotations

from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls, qn

#: 多項式近似の次数と、移動平均の区間 (= 書けるのは名前だけなので、読みやすい最小の値で固定する)
POLY_ORDER = 2
MOVING_PERIOD = 2
#: 誤差棒と近似線の線の太さ (EMU。0.75 pt)
ADDED_LINE = 9525
#: 近似線の線の種類 (= 系列の線と見分けるために破線)
TREND_DASH = "sysDash"
#: 値の軸の向きを `c:errDir` に書かない種類 (= 横棒の誤差棒は値の向きが 1 つで、書くと向きが食い違う)
NO_DIRECTION = ("bar",)
#: 誤差棒を値でなく表の外の値で持つ印 (= `c:errValType`)
CUSTOM, FIXED = "cust", "fixedVal"


def add_error_bars(series, errors: tuple[float, ...], colour: str, *, plot: str) -> None:
    """Put error bars of ± `errors` on a series (= one number for every point, or one for each point).

    `colour` は線の色 (= 系列の色の濃さと見分けるため、本文の色)。`plot` は、グラフの描き方 (= 横棒だけは向きを
    書かない)。点ごとの値は、表の外の `c:numLit` で持つ (= PowerPoint の「データの編集」には出ない)。
    """
    bars = parse_xml(f'<c:errBars {nsdecls("c", "a")}>{_direction(plot)}<c:errBarType val="both"/>'
                     f'<c:errValType val="{FIXED if len(errors) == 1 else CUSTOM}"/><c:noEndCap val="0"/>'
                     f'{_amounts(errors)}{_line(colour)}</c:errBars>')
    _before_numbers(series).addprevious(bars)


def add_trendline(series, kind: str, colour: str) -> None:
    """Put a trendline of the kind `kind` (= a `c:trendlineType`: linear, exp, log, poly, power, movingAvg) on a series.

    破線で、式も決定係数も印字しない。書ける名前は、読む側の `overlays.TRENDS` が持つ。
    """
    extra = {"poly": f'<c:order val="{POLY_ORDER}"/>', "movingAvg": f'<c:period val="{MOVING_PERIOD}"/>'}.get(kind, "")
    line = _line(colour, dash=TREND_DASH)
    trend = parse_xml(f'<c:trendline {nsdecls("c", "a")}>{line}<c:trendlineType val="{kind}"/>{extra}'
                      '<c:dispRSqr val="0"/><c:dispEq val="0"/></c:trendline>')
    # 近似線は、同じ系列の誤差棒より前 (= 誤差棒が先に書かれていれば、その前)
    first = series.find(qn("c:errBars"))
    (first if first is not None else _before_numbers(series)).addprevious(trend)


def _direction(plot: str) -> str:
    return "" if plot in NO_DIRECTION else '<c:errDir val="y"/>'


def _amounts(errors: tuple[float, ...]) -> str:
    """The size of the bars: one fixed number, or a literal list for the plus side and the minus side."""
    if len(errors) == 1:
        return f'<c:val val="{errors[0]:g}"/>'
    points = "".join(f'<c:pt idx="{index}"><c:v>{value:g}</c:v></c:pt>' for index, value in enumerate(errors))
    literal = f'<c:numLit><c:formatCode>General</c:formatCode><c:ptCount val="{len(errors)}"/>{points}</c:numLit>'
    return f"<c:plus>{literal}</c:plus><c:minus>{literal}</c:minus>"


def _line(colour: str, *, dash: str = "") -> str:
    """The `c:spPr` of a thin line in one colour (= optionally dashed)."""
    pattern = f'<a:prstDash val="{dash}"/>' if dash else ""
    return (f'<c:spPr><a:ln w="{ADDED_LINE}" cap="flat"><a:solidFill><a:srgbClr val="{colour}"/></a:solidFill>'
            f"{pattern}</a:ln></c:spPr>")


def _before_numbers(series):
    """The child of a series the added elements stand before: its categories, or a point chart's x numbers."""
    return next(child for child in series if child.tag in (qn("c:cat"), qn("c:xVal")))
