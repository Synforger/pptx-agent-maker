"""The road to a goal, as arrowheads."""

from __future__ import annotations

from ..core.read import LOOK_KEYS, only_keys, read_card, read_weight, Spec
from ..core.registry import PageTypeError
from ..core.stack import aligned_rows
from .compose import expansion


@expansion("roadmap", needs=["stages"], takes=["align_rows"], figure=True)
def _roadmap(spec: Spec) -> dict:
    """The road to a goal: stages left to right as arrowheads, each holding what it delivers.

    段は `name` (= 矢羽根の中。時期と版を「11 月上旬 | 0.4.0」のように書く) と `nodes`
    (= flow と同じ 2 通りの書き方と `tone`、`icon`)。**`nodes` は省ける** (= 矢羽根だけの段。
    全部の段で省けば、矢羽根の帯だけが立つ。一部の段だけ省けば、その段の下は空く)。flow の段は
    中身が要る型なので、省けない。**最後の段だけ** `goal = true` を書ける (= 到達点。濃い地で、
    名前を一回り大きく置く)。`align_rows` は flow と同じ。

    `weight` は段の幅の比 (= 0 より大きい数。書かなければ 1 で、全部の段が書かなければ等分。
    一部の段だけ書いてもよい)。段の下のノードは、自分の列の幅で折り返す。

    矢羽根は最初の段が左の平らな形、2 段目からが左の切り欠いた形で、先が次の段の切り欠きに
    噛み合う。向きは矢羽根が示すので、段の間に「→」は置かない。
    """
    stages = spec.get("stages") or []
    if len(stages) < 2:
        raise PageTypeError("roadmap: a road needs at least two stages")
    for number, stage in enumerate(stages, start=1):
        what = f"roadmap: stage {number}"
        if not isinstance(stage, dict):
            raise PageTypeError(f"{what} is {stage!r} — write it as a table "
                                "{ name = …, nodes = […], goal = … }")
        only_keys(stage, {"name", "nodes", "goal", "weight", *LOOK_KEYS}, what)
        if not str(stage.get("name", "")).strip():
            raise PageTypeError(f"{what} has no `name` — an arrowhead says when it is")
        goal = stage.get("goal", False)
        if not isinstance(goal, bool):
            raise PageTypeError(f"{what}: `goal` is true or false, not {goal!r}")
        if goal and number != len(stages):
            raise PageTypeError(
                f"{what} is marked as the goal, but the goal is where the road ends — "
                "only the last stage takes `goal = true`")
    weights = [read_weight(stage, f"roadmap: stage {number}") for number, stage in enumerate(stages, start=1)]
    aligned = aligned_rows(spec, "roadmap")
    goal = bool(stages[-1].get("goal"))
    nodes = [list(stage.get("nodes") or []) for stage in stages]
    for number, column in enumerate(nodes, start=1):
        for index, node in enumerate(column, start=1):
            read_card(spec, node, f"roadmap: stage {number}, node {index}")   # ノードは言葉とアイコンだけ (= `rows` は持てない)

    arrows = []
    for index, (stage, weight) in enumerate(zip(stages, weights)):
        last = index == len(stages) - 1
        arrow = {"name": stage["name"], **{key: stage[key] for key in LOOK_KEYS if key in stage}}
        if index == 0:
            arrow["first"] = True
        if last and goal:
            arrow["goal"] = True
        if not last:
            arrow["reach"] = "m"              # 先は次の段の切り欠きに入る (= 次の列の頭まで)
        arrows.append({"chevron": arrow, "weight": weight})
    rows = [{"gap": "m", "cells": arrows}]
    if aligned:
        # 同じ順番のノードは、段をまたいで同じ高さに並ぶ (= 行ごとに一番高いノードの高さ)
        for position in range(max(map(len, nodes))):
            rows.append({"gap": "m", "above": "s", "cells": [
                {"card": column[position], "weight": weight} if position < len(column) else {"text": "", "weight": weight}
                for column, weight in zip(nodes, weights)]})
    elif any(nodes):
        # 段ごとに、自分の言葉の高さで積む (= 頁の高さを使う資料では、積んだ物が残りの高さを分け合う)
        stacks = [{"rows": [{"above": "s", "cells": [{"card": node}]} for node in column], "weight": weight}
                  if column else {"text": "", "weight": weight} for column, weight in zip(nodes, weights)]
        rows.append({"gap": "m", "above": "s", "cells": stacks})
    return {"rows": rows}
