"""The kinds of chart the toolkit draws with shapes itself, because a PowerPoint chart has no such kind: `DRAWN_KINDS`.

Called by `place_chart` (= it hands a chart of one of these kinds here) and by `bars.KINDS` (= the kinds a chart can be).
1 種類は 1 file で、この folder の直下に置く。足す時は、その file の置く関数を `DRAWN_KINDS` に 1 行で登録する。

図形で描くグラフは、数を宣言の表 (= 普通のグラフと同じ `series` の書き方) で持つ。PowerPoint の「データの編集」では
直せないので、数を直す時は宣言を直して組み直す。
"""

from __future__ import annotations

from typing import Callable

from .....geometry import Rect
from .....parts.page import Page
from ....core.read import Spec
from .boxplot import place_boxplot
from .funnel import place_funnel
from .gauge import place_gauge
from .heatmap import place_heatmap
from .sankey import place_sankey
from .stock import place_stock
from .treemap import place_treemap

#: 1 つの図形で描くグラフを頁に置く関数。引数は (頁・頁の宣言・書かれたグラフ・置く矩形・エラー文の頭・字と線の見た目)
DrawnPlacer = Callable[[Page, Spec, dict, Rect, str, dict], None]

#: 図形で描くグラフの種類の名前 → 置く関数
DRAWN_KINDS: dict[str, DrawnPlacer] = {"treemap": place_treemap, "funnel": place_funnel, "heatmap": place_heatmap, "gauge": place_gauge, "boxplot": place_boxplot, "sankey": place_sankey, "stock": place_stock}

__all__ = ("DRAWN_KINDS", "DrawnPlacer")
