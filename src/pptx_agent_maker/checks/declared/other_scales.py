"""Charts of one page with one value axis in two ranges, and bars that do not start at 0 (= told without stopping).

同じ名前の値の軸を持つグラフが 1 頁に並ぶと、読み手は棒の長さと線の高さをそのまま比べる。範囲が違えば、
比べた結果が逆になる。棒の長さは値そのものを言うので、0 でない所から始まる軸は差を大きく見せる。

言うのは、宣言から範囲が決まる時だけ ― 軸の範囲 (= `scale`・`ticks`) が違う時と、範囲を書かないグラフの
一番大きい値が `APART` 倍以上違う時 (= PowerPoint は数から範囲を選ぶので、同じにならない)。値の軸の名前が
無いグラフ、100% の積み、滝グラフの書かない範囲は比べない。対数の軸は 0 から始まらないので、始まりは見ない。

止めないのは、違う量に同じ名前を付けた頁や、差を見せるために範囲を絞る頁があるため。案件が
`[checks] other_scales = false` で外せる。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...layout.parts.elements import Chart
from .._internal.arrangement import charts
from .._internal.laid_pages import laid_pages
from ..finding import Finding

if TYPE_CHECKING:
    from ...layout.tokens import Theme
    from ...project.files.manifest import Manifest

NAME = "other_scales"
STOPS = False
#: 範囲を書かない 2 つのグラフを、違う範囲になると言い切る、一番大きい値の比
APART = 1.5
#: 0 から始まるはずの描き方 (= 棒の長さが値)
BARS = ("bar", "column", "stacked", "histogram")


def _value_name(chart: Chart) -> str:
    return (chart.x_title if chart.plot == "bar" else chart.y_title).strip()


def _fixed(chart: Chart) -> tuple[float, float] | None:
    """The range the manifest or the toolkit holds the value axis to (= None when PowerPoint picks it)."""
    held = chart.scale or chart.pinned
    return None if held is None else (held.low, held.high)


def _largest(chart: Chart) -> float | None:
    """The largest amount an axis left to PowerPoint has to reach (= None when it cannot be told)."""
    if chart.plot == "waterfall" or chart.percent or chart.plane is not None:
        return None
    series = [each.values for each in chart.series if not each.y2]
    if chart.plot in ("stacked", "stacked_area"):
        series = [tuple(sum(value or 0 for value in column) for column in zip(*series))]
    numbers = [value for values in series for value in values if value is not None]
    return max(numbers) if numbers and max(numbers) > 0 else None


def _ranges_differ(first: Chart, second: Chart) -> str:
    """What differs between the value axes of two charts (= "" when they cannot be told apart)."""
    if first.percent or second.percent:
        return ""
    held = _fixed(first), _fixed(second)
    if all(held):
        if held[0] != held[1]:
            return " against ".join(f"{low:g} to {high:g}" for low, high in held)
        return ""
    if any(held):
        low, high = held[0] or held[1]
        top = _largest(second if held[0] else first)
        if top is not None and (top > high or top * APART < high):
            return f"{low:g} to {high:g} against a range picked for numbers up to {top:g}"
        return ""
    tops = _largest(first), _largest(second)
    if all(tops) and max(tops) >= APART * min(tops):
        return f"ranges picked for numbers up to {tops[0]:g} and up to {tops[1]:g}"
    return ""


def _cut(chart: Chart) -> bool:
    """Whether the bars stand on something other than 0."""
    held = _fixed(chart)
    if chart.plot not in BARS or held is None or (chart.scale is not None and chart.scale.base):
        return False
    negative = any(value is not None and value < 0 for each in chart.series for value in each.values)
    return held[0] > 0 or (held[0] < 0 and not negative)


def run(manifest: Manifest, theme: Theme | None = None, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    findings: list[Finding] = []
    for page in laid_pages(manifest, theme):
        found = charts(page.elements)
        said = []
        cut = [chart for chart in found if _cut(chart)]
        if cut:
            said.append(f"bars on an axis that starts at {_fixed(cut[0])[0]:g}, not 0 — start it at 0, or draw lines")
        first_of: dict[str, Chart] = {}
        for chart in found:
            name = _value_name(chart)
            if not name:
                continue
            first = first_of.setdefault(name, chart)
            differ = _ranges_differ(first, chart) if first is not chart else ""
            if differ:
                said.append(f"two charts of \"{name}\" stand on {differ} — write one `scale` for both")
                break
        if said:
            findings.append(Finding(NAME, page.number, page.title, "; ".join(said)))
    return findings
