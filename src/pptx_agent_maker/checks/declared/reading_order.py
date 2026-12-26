"""3 figures or more on a page, and no number that says which to read first (= told without stopping a build).

データや種類の違う図が 3 つ以上載る頁は、読む順を箱の見出しの番号 (= ①②③ か 1. 2. 3.) で言う (= 作法
`craft.md`)。図と数えるのは、絵・グラフ・線表・円の重なり。比べるために 1 段に並べた絵と、同じ軸のグラフの
1 段の並びは、1 つに数える。矢印のある頁は、矢印が順を言うので見ない。

止めないのは、順の無い並び (= 一覧として見せる図) があるため。図の中身が違うかどうかは測れない。案件が
`[checks] reading_order = false` で外せる。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...layout.parts.elements import Ellipse, Line, Text
from .._internal.arrangement import NAMING, charts, order_number, pictures, row_of
from .._internal.laid_pages import LaidPage, laid_pages
from ..finding import Finding

if TYPE_CHECKING:
    from ...layout.tokens import Theme
    from ...project.files.manifest import Manifest

NAME = "reading_order"
STOPS = False
#: 読む順の番号が要る図の数
MANY = 3


def figure_units(page: LaidPage) -> int:
    """How many figures a reader has to take one after another."""
    whole = page.data.get("type") in ("figures", "figure_grid")
    units = {("picture", "" if whole else row_of(picture.where)) for picture in pictures(page.elements)}
    units |= {("chart", row_of(chart.where), chart.plot, chart.x_title, chart.y_title)
              for chart in charts(page.elements)}
    units |= {("timeline", each.where) for each in page.elements if each.part == "timeline"}
    units |= {("overlap", each.where) for each in page.elements if isinstance(each, Ellipse) and each.part == "overlap"}
    return len(units)


def run(manifest: Manifest, theme: Theme | None = None, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    findings: list[Finding] = []
    for page in laid_pages(manifest, theme):
        units = figure_units(page)
        if units < MANY or any(isinstance(each, Line) and each.arrow for each in page.elements):
            continue
        numbers = [each for each in page.elements
                   if isinstance(each, Text) and each.kind in NAMING and order_number(each.text) is not None]
        if len(numbers) < 2:
            findings.append(Finding(
                NAME, page.number, page.title,
                f"{units} figures and no number that says which to read first — put each in a panel whose heading "
                "starts with ①②③"))
    return findings
