"""A declared chart of categories with an axis that has no name.

軸が何かを言わないグラフは読めない (= 棒に付いた数字も、何の数かは言わない)。軸の名前は、値の軸も項目の軸も
単位も含めて書く ― 縦のグラフは値の軸が `y`・項目の軸が `x`、横棒はその逆。項目の軸も、項目の名前が並ぶだけでは
何の並びかが読めない (= 「クラス」「月」)。

見るのは宣言で組む頁の、項目を持つグラフ (= 頁の直下でも、`compose` のマスの中でも)。度数分布 (= `histogram`) は、
値の軸が度数 (= `y`)、項目の軸が数えた量 (= `x`)。点のグラフと泡のグラフは 2 つの軸の名前が無ければ組めない
(= 型が止める)。第 2 の値の軸の名前 (= `y2`) も、無ければ型が止める。放射状のグラフは、軸が輪と項目の名前で、型が
`x`・`y` を拒む (= 名前を付ける口が無い)。点の列と、円とドーナツと、数字も軸も出さない小さな棒 (= `bare`) は軸を持たない。
"""

from __future__ import annotations

from ..finding import Finding

NAME = "unnamed_axis"

#: 軸の名前を書けるグラフの種類と、(値の軸の名前を書くキー, 項目の軸の名前を書くキー)
AXES = {"bar": ("x", "y"), "column": ("y", "x"), "line": ("y", "x"), "area": ("y", "x"), "stacked_area": ("y", "x"),
        "stacked": ("y", "x"), "waterfall": ("y", "x"), "histogram": ("y", "x")}


def _unnamed(written) -> list[tuple[str, list[str]]]:
    """(kind, the axes it leaves unnamed) for each chart under `written` with an unnamed axis, in the order written."""
    found: list[tuple[str, list[str]]] = []
    if isinstance(written, dict):
        chart = written.get("chart")
        if isinstance(chart, dict) and chart.get("kind") in AXES and not chart.get("bare", False):
            value, category = AXES[chart["kind"]]
            missing = [f"the {axis} axis in `{key}`" for axis, key in (("value", value), ("category", category))
                       if not str(chart.get(key, "")).strip()]
            if missing:
                found.append((str(chart["kind"]), missing))
        for key, value in written.items():
            if key != "chart":
                found.extend(_unnamed(value))
    elif isinstance(written, list):
        for value in written:
            found.extend(_unnamed(value))
    return found


def run(manifest, theme=None, config: dict | None = None) -> list[Finding]:
    """A project may switch the check off (= `[checks] unnamed_axis = false`)."""
    if (config or {}).get(NAME, True) is False:
        return []
    findings: list[Finding] = []
    for number, entry in enumerate(manifest.entries, start=1):
        if entry.kind != "declare":
            continue
        for kind, missing in _unnamed(entry.data):
            findings.append(Finding(
                NAME, number, str(entry.data.get("title", ""))[:60],
                f"a {kind} chart with no name for {' and '.join(missing)} — say what each axis is, with its unit"))
    return findings
