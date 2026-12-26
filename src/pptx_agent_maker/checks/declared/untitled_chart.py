"""A chart among several on a page that nothing names (= told without stopping a build).

グラフが 1 頁に 2 つ以上在ると、題だけではどれが何のグラフか分からない。名前と数えるのは、グラフを持つ
入れ物・カードの見出しと、すぐ上の名前の文章 (= 短く、文でない物)。値の軸の名前と系列の名前は、グラフの
名前に数えない。表のセルのグラフと、表の列に揃えたグラフ (= 表の行が名前を持つ) は見ない。

止めないのは、並びの意味がほかの形 (= 表の行、色) で言われている頁があるため。案件が
`[checks] untitled_chart = false` で外せる。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .._internal.arrangement import charts, headed, name_above
from .._internal.laid_pages import laid_pages
from ..finding import Finding

if TYPE_CHECKING:
    from ...layout.tokens import Theme
    from ...project.files.manifest import Manifest

NAME = "untitled_chart"
STOPS = False


def run(manifest: Manifest, theme: Theme | None = None, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    findings: list[Finding] = []
    for page in laid_pages(manifest, theme):
        found = charts(page.elements)
        if len(found) < 2:
            continue
        bare = [chart for chart in found if not chart.aligned and not headed(page.elements, chart)
                and not name_above(page.elements, chart.rect)]
        if bare:
            findings.append(Finding(
                NAME, page.number, page.title,
                f"{len(bare)} of {len(found)} charts have no name — put each in a panel with a heading, or a line "
                "of words right above it"))
    return findings
