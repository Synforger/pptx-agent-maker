"""Stages left to right, each holding its nodes — or, turned, stages top to bottom: `flow`, written as rows or as cells on a grid.

ノードは字の下に段 (= `rows`。compose の頁と同じ書き方) を持てる。ノードは、中の絵を幅から決まる高さで数えるカード
(= マスの `fit = true`。`core/rows.py`) で、残りの高さを配る先が無い。本体に入りきらない時は、幅から高さを決めた段
(= 中の絵) だけが、縮められる分の比で縮む (= `stack` と格子の行が持つ)。幅から高さを決められない部品
(= グラフ・輪・重なり・型) と、ノードの中の `id` と凡例のマスは止める。
"""

from __future__ import annotations

from ..core.read import Spec
from ..core.registry import PageTypeError
from ..core.stack import aligned_rows
from .compose import expansion

#: 流れの向き。`right` は段を左から右 (= 既定)、`down` は段を上から下
DIRECTIONS = ("right", "down")
#: 段と段の間の列の幅 (= 段の幅の比 1 に対する、「→」の列の比)
ARROW_WEIGHT = 0.18


@expansion("flow", needs=["stages"], takes=["align_rows", "direction"], figure=True)
def _flow(spec: Spec) -> dict:
    """Stages left to right, each holding its nodes, each with what is settled below.

    `direction = "down"` は、段を上から下へ並べる (= `_down`。段の中のノードは横に並び、2 つ以上ならそこが分岐になる)。

    `align_rows = true` は、同じ順番のノードを段をまたいで横に揃える (= 行が「誰の仕事か」のような意味を持つ頁のため。
    行の高さはその行で一番高いノードに合わせる)。書かなければ、ノードは段ごとに自分の言葉の高さで積まれる。

    ⚠ **段の間の向きは文字で置く** (= `marker`)。矢印のプリセット 1 つで PowerPoint が修復を言い出した実例がある。
    """
    stages = spec.get("stages")
    if len(stages) < 2:
        raise PageTypeError("flow: a flow needs at least two stages")
    direction = _direction(spec)
    for stage in stages:
        if not stage.get("nodes"):
            raise PageTypeError(f"flow: stage {stage['name']!r} has no nodes")
    if direction == "down":
        return _down(spec, stages)
    return _across(stages) if aligned_rows(spec, "flow") else _right(stages)


def _direction(spec: Spec) -> str:
    """The way a flow runs, `right` unless the page says it runs down."""
    direction = spec.get("direction", "right")
    if not isinstance(direction, str) or direction not in DIRECTIONS:
        raise PageTypeError(
            f"flow: `direction` is {direction!r} — a flow runs {' or '.join(repr(way) for way in DIRECTIONS)}")
    return direction


def _right(stages: list) -> dict:
    """A flow that runs right, written as rows: the names, the stacks of nodes with an arrow between two stages, what is settled.

    見出しの段・ノードの段・段の下の字の段の 3 つ。段の間に、見出しの段では空の列、ノードの段では「→」の列 (= 比
    `ARROW_WEIGHT`) を置く。ノードは段の中で `gap_s` ずつ離して積む。段が頁に入らない時の縮めは `stack` が持つ。
    """
    def between(arrow: dict, make) -> list[dict]:
        """One cell for each stage, and `arrow` between two of them."""
        cells: list[dict] = []
        for index, stage in enumerate(stages):
            if index:
                cells.append({**arrow, "weight": ARROW_WEIGHT})
            cells.append(make(stage))
        return cells

    heading = between({"text": ""}, lambda stage: {"text": str(stage["name"]), "role": "stage"})
    stacks = between({"text": "→", "role": "marker"}, lambda stage: {"rows": [
        {"above": "s", "cells": [{"card": node, "fit": True}]} for node in stage["nodes"]]})
    rows = [{"gap": "s", "cells": heading}, {"gap": "s", "above": "s", "cells": stacks}]
    if any(stage.get("settled") for stage in stages):
        rows.append({"gap": "s", "above": "s", "cells": between(
            {"text": ""}, lambda stage: {"text": str(stage.get("settled", "")), "role": "remark"})})
    return {"rows": rows}


def _across(stages: list) -> dict:
    """A flow that runs right with its rows lined up (= `align_rows`), written as cells on a grid inside one cell.

    列は段と「→」の列が交互に、行は見出し・位置ごとのノード・段の下の字 (= 行の高さはその行で一番高いマス)。「→」は
    全部の位置の行をまたぐ 1 つのマス。行の高さが頁に入らない時の縮めは、格子の行が持つ。
    """
    count = max(len(stage["nodes"]) for stage in stages)
    cells: list[dict] = []
    for index, stage in enumerate(stages):
        column = 2 * index + 1
        if index:
            cells.append({"at": [2, column - 1], "span": [count, 1], "text": "→", "role": "marker"})
        cells.append({"at": [1, column], "text": str(stage["name"]), "role": "stage"})
        cells.extend({"at": [2 + position, column], "card": node, "fit": True}
                     for position, node in enumerate(stage["nodes"]))
        if stage.get("settled"):
            cells.append({"at": [count + 2, column], "text": str(stage["settled"]), "role": "remark"})
    widths = [share for index in range(len(stages)) for share in ((ARROW_WEIGHT, 1.0) if index else (1.0,))]
    return _in_a_cell({"columns": widths, "rows": "content", "gap": "s"}, cells)


def _down(spec: Spec, stages: list) -> dict:
    """Stages top to bottom, written as cells on a grid inside one cell: a name column as wide as its longest name, and the rest.

    左から右の流れ図を転置した形。**段の中のノードは横に並ぶ** ― 1 つなら段の幅いっぱい、2 つ以上なら等分で、そこが
    横への分岐になる (= 分岐と合流は、段ごとのノードの数で書く)。段の名前は 1 行で立ち (= 列の幅は、いちばん長い名前の幅)、
    段の下の字 (= `settled`) は、その段のノードの下に置く。段と段の間に、向きの字を 1 つ。
    """
    if "align_rows" in spec.data:
        raise PageTypeError(
            "flow: `align_rows` lines up the nodes of a flow that runs right — in one that runs down, "
            "the nodes of a stage already share its height")
    cells: list[dict] = []
    row = 0
    for index, stage in enumerate(stages):
        if index:
            row += 1
            cells.append({"at": [row, 2], "text": "↓", "role": "marker"})
        row += 1
        cells.append({"at": [row, 1], "text": str(stage["name"]), "role": "name"})
        cells.append({"at": [row, 2],
                      "rows": [{"gap": "m", "cells": [{"card": node, "fit": True} for node in stage["nodes"]]}]})
        if stage.get("settled"):
            row += 1
            cells.append({"at": [row, 2], "text": str(stage["settled"]), "role": "remark"})
    return _in_a_cell({"columns": ["content", 1], "rows": "content", "gap": ["m", "s"]}, cells)


def _in_a_cell(grid: dict, cells: list[dict]) -> dict:
    """One row that takes the body, holding a grid (= its cells stand on the whole body, not kept off its edges)."""
    return {"rows": [{"weight": 1, "cells": [{"grid": grid, "cells": cells}]}]}
