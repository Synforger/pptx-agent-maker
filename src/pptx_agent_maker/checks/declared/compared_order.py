"""The same 3 names or more in one order on one page and in another on a later one (= told without stopping).

比べる相手 (= 手法・担当・条件) の並びが頁ごとに変わると、読み手は前の頁の位置を当てにできない。見るのは
グラフの系列と項目、表の頭の行 (= 1 列目を除く)、1 段に並べた絵の名前で、同じ名前の組を資料の中で追う。

止めないのは、値の大きい順に並べ直す頁があるため。名前の 1 つでも違う組は、別の組に数える。案件が
`[checks] compared_order = false` で外せる。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...layout.parts.elements import Table, Text
from .._internal.arrangement import charts, row_of
from .._internal.laid_pages import LaidPage, laid_pages
from ..finding import Finding

if TYPE_CHECKING:
    from ...layout.tokens import Theme
    from ...project.files.manifest import Manifest

NAME = "compared_order"
STOPS = False
#: 並びとして追う名前の数
FEWEST = 3


def orders(page: LaidPage) -> list[tuple[str, ...]]:
    """Every run of names the page lines up, in the order it shows them."""
    found: list[tuple[str, ...]] = []
    for chart in charts(page.elements):
        found.append(tuple(chart.categories))
        # 滝グラフの系列は、道具が棒を浮かせるために作る物で、書いた人の名前ではない
        if chart.plot != "waterfall":
            found.append(tuple(series.name for series in chart.series if not series.target))
    found.extend(tuple(table.rows[0][1:]) for table in page.elements
                 if isinstance(table, Table) and table.header and table.rows)
    captions: dict[str, list[Text]] = {}
    for each in page.elements:
        if isinstance(each, Text) and each.kind == "caption":
            captions.setdefault(row_of(each.where), []).append(each)
    found.extend(tuple(each.text for each in sorted(row, key=lambda each: each.rect.left)) for row in captions.values())
    return [names for names in found if len(names) >= FEWEST and len(set(names)) == len(names)]


def run(manifest: Manifest, theme: Theme | None = None, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    findings: list[Finding] = []
    first: dict[frozenset, tuple[tuple[str, ...], int]] = {}
    for page in laid_pages(manifest, theme):
        for names in orders(page):
            order, number = first.setdefault(frozenset(names), (names, page.number))
            if order != names and number != page.number:
                findings.append(Finding(
                    NAME, page.number, page.title,
                    f"{', '.join(names[:4])} — page {number} shows these as {', '.join(order[:4])}; keep one order "
                    "in a deck"))
                break
    return findings
