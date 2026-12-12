"""Heights brought down together when they do not fit: how much each can give, and the cut each takes (= `bring_down`).

足りない高さを、縮められる分 (= 高さと下限の差) の比で配る。縮めるのは、幅から高さが決まる段 (= 箱の中の絵) だけで、
字の段は縮めない。呼ぶのは段と格子の行の組み方 (`core/rows.py` の `stack`・`_content_rows`)。下限は、箱の中の字と
自分の高さの段と、絵に 0 を配った時の高さ (= `fitted_box_height(least=True)`)。
"""

from __future__ import annotations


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
