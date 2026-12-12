"""Boxes brought down together when they do not fit: how much each can give, and the columns and rows of a flow cut by it.

足りない高さを、縮められる分 (= 高さと下限の差) の比で配る。縮めるのは、幅から高さが決まる段 (= ノードの中の絵) だけで、
字の段は縮めない。呼ぶのは流れ図 (`bodies/flow.py`)。下限は、箱の中の字と自分の高さの段と、絵に 0 を配った時の高さ
(= `core/rows.py` の `fitted_box_height(least=True)`)。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...parts.page import Page
from .read import Spec
from .stack import stood

if TYPE_CHECKING:
    from .rows import Box


def capped_columns(page: Page, spec: Spec, stacks: list, stack: int, room: int, wide: int) -> tuple[list, int]:
    """The stacks of a flow that runs right with each stage taller than `room` brought down to it, as far as they can be.

    縮めるのは、幅から高さを決めた段 (= 中の絵) だけで、縮められる分 (= 箱の高さと、その段に 0 を配った時の高さの差) に
    比例して分ける。縮めきっても入らない段は、そのまま残す (= 呼ぶ側が止める)。
    """
    gap = page.theme.spacing.gap_s
    capped = []
    for column in stacks:
        over = stood([tall for _node, tall in column], gap) - room
        cut = bring_down([tall for _node, tall in column], [lowest(page, spec, node, wide) for node, _tall in column],
                         over) if over > 0 else None
        capped.append(column if cut is None else [(node, tall) for (node, _tall), tall in zip(column, cut)])
    return capped, max(stood([tall for _node, tall in column], gap) for column in capped)


def capped_rows(page: Page, spec: Spec, stacks: list, stack: int, room: int, wide: int) -> tuple[list, int]:
    """The stacks of a flow whose rows line up, brought down to `room` row by row, as far as they can be.

    行は段をまたいで同じ高さなので、縮める単位は行。行の縮められる分は、行の高さと、その行のノードの下限の最大の差
    (= 一番縮められないノードが決める)。入らなければ、そのまま返す (= 呼ぶ側が止める)。
    """
    gap = page.theme.spacing.gap_s
    count = max(map(len, stacks))
    heights = [next(column[index][1] for column in stacks if index < len(column)) for index in range(count)]
    floors = [max(lowest(page, spec, column[index][0], wide) for column in stacks if index < len(column))
              for index in range(count)]
    cut = bring_down(heights, floors, stack - room)
    if cut is None:
        return stacks, stack
    return [[(node, cut[index]) for index, (node, _tall) in enumerate(column)] for column in stacks], stood(cut, gap)


def bring_down(heights: list[int], floors: list[int], over: int) -> list[int] | None:
    """Heights brought down by `over` in all, each by its share of what it can give above its floor.

    縮められる分 (= 高さ − 下限) の比で配る。足りなければ None (= 縮めきっても入らない)。
    """
    gives = [tall - floor for tall, floor in zip(heights, floors)]
    if sum(gives) < over:
        return None
    cuts = [over * give // sum(gives) for give in gives]
    # 割り切れずに残った分は、縮められる最後の箱が持つ
    last = max(index for index, give in enumerate(gives) if give)
    cuts[last] += over - sum(cuts)
    return [tall - cut for tall, cut in zip(heights, cuts)]


def lowest(page: Page, spec: Spec, node: "Box", width: int) -> int:
    """How low a node may be brought (= its words and the rows of their own height, the rows a picture takes at none)."""
    from .rows import fitted_box_height          # (= `rows.py` が `bring_down` を読むので、ここは呼ぶ時に引く)
    return fitted_box_height(page, spec, node, width, least=True)
