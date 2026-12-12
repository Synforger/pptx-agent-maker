"""A radar chart (= `kind = "radar"`): one spoke for each category, a web of rings for the value axis, a line for each series.

Called by `bars.read_plan` (to refuse what a radar does not take). 項目ごとの評価を 1 つの形で見比べるグラフ。系列の
色の決まりは折れ線と同じで、数字は付けず (= 輪の目盛りで読む)、値の軸の範囲を書けば (= `scale`) 輪の間が揃う。
"""

from __future__ import annotations

from ...core.read import only_keys
from ...core.registry import PageTypeError

#: 放射状のグラフが読むキー (= 軸の名前も、注記も、積み上げも持たない。軸は輪で、項目は軸の先の名前)
RADAR_KEYS = ("kind", "categories", "series", "data", "highlight", "highlight_tone", "unit", "labels", "scale",
              "legend")
#: 数字を書かなければ付けない種類 (= 輪の目盛りで読む。点ごとの数字は、隣の軸の数字に重なる)
UNLABELLED = ("radar",)
#: 項目の数の下限 (= 2 つでは線になり、3 つめから形になる)
FEWEST_SPOKES = 3


def read_radar(written: dict, kind: str, what: str) -> None:
    """Refuse what a radar does not take: axis names, callouts, notes, a second value axis."""
    only_keys(written, set(RADAR_KEYS), what,
              f" A {kind} shows how several series compare on the same categories: the categories are its spokes "
              "and its rings are the value axis, so it has no axis names, no callouts and no second axis.")


def check_spokes(categories: list[str], what: str) -> None:
    """Refuse a radar with fewer spokes than make a shape (= two categories are a line, drawn better as one)."""
    if len(categories) < FEWEST_SPOKES:
        raise PageTypeError(f"{what}: a radar has a spoke for each category, and {len(categories)} make no shape — "
                            f"at least {FEWEST_SPOKES}; a line or a bar chart shows fewer")
