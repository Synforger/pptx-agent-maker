"""The ranges of the two value axes of a chart with a second one, worked out so each amount has a band of its own.

Called by `place_chart` for a chart whose series put a line on the second axis (= `on = "y2"`). 描く側に軸の範囲を
任せると、第 2 の軸の折れ線の点が棒の高さの帯に入り、折れ線の数字が棒やその数字に重なる。ここは左の軸の系列を
描く範囲の下の帯に、第 2 の軸の折れ線を上の帯に収める範囲を決める。帯の間には、棒の上に付く数字の行が入る。
"""

from __future__ import annotations

import math

from ....parts.elements import Bands
from ....parts.scales import MOST_TICKS
from .pointing import nice_step
from .plan import Plan

#: 左の軸の系列が届く高さの上限 (= 描く範囲の高さに対する比。棒の上の数字は、この上の帯の間に付く)
LOWER_TOP = 0.55
#: 第 2 の軸の折れ線の帯の下端と上端 (= 下端と `LOWER_TOP` の間が帯どうしの間。上端の上に、点の上の数字が付く)
UPPER_BOTTOM = 0.7
UPPER_TOP = 0.9
#: 1 本の軸に置く目盛りの数の目安 (= 目盛りの間は、帯の幅から引いた軸の長さをこの数で割った、きりの良い数)
TICKS = 10


def held_bands(plan: Plan) -> Bands | None:
    """Both value axes, or None for a chart with no second axis."""
    if not plan.on_y2:
        return None
    first = [value for number, (_name, values, _tone) in enumerate(plan.series) if not plan.on_y2[number]
             for value in values]
    second = [value for number, (_name, values, _tone) in enumerate(plan.series) if plan.on_y2[number]
              for value in values]
    # 左の軸は 0 から立つ (= 棒の高さが値の比。値の軸を隠したグラフの決まりと同じ)
    low, high, step = _held(min(first), max(first), 0, LOWER_TOP, ground=0 if min(first) >= 0 else None)
    second_low, second_high, second_step = _held(min(second), max(second), UPPER_BOTTOM, UPPER_TOP)
    return Bands(low, high, step, second_low, second_high, second_step)


def fraction(value: float, low: float, high: float) -> float:
    """How high a value stands on an axis from `low` to `high` (= 0 at the bottom of the plot, 1 at its top)."""
    return (value - low) / (high - low)


def _held(lowest: float, highest: float, bottom: float, top: float, *,
          ground: float | None = None) -> tuple[float, float, float]:
    """(low, high, step) of an axis on which `lowest` stands at `bottom` or above and `highest` at `top` or below.

    目盛りの間はきりの良い数 (= 1・2・5 の 10 の累乗倍) で、軸の端は目盛りの上に乗る。`ground` を言えば下端はそこ。
    目盛りの数を 1 つずつ増やして、最初に入る軸を取る (= 帯の外へは値を出さない)。
    """
    span = highest - (lowest if ground is None else ground) or abs(highest) or 1
    step = nice_step(span / (top - bottom) * 5 / TICKS)
    while True:
        for count in range(1, MOST_TICKS + 1):
            whole = count * step
            low = ground if ground is not None else math.floor((lowest - bottom * whole) / step) * step
            high = low + whole
            if fraction(lowest, low, high) >= bottom - 1e-9 and fraction(highest, low, high) <= top + 1e-9:
                return low, high, step
        step = nice_step(step * 10)
