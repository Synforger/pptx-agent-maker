"""Which lines a file would lose when a newer version replaces it.

誰が呼ぶか: `refresh` (= 手の入った file を置き換える前に、消える行を見せるため)。file には触らない。
"""

from __future__ import annotations


def lost_lines(current: str, new: str) -> list[str]:
    """The lines of `current` that `new` lacks, each once, in the order they stand (= blank lines are not counted).

    行の頭の空白は比べる (= yaml では字下げが意味を持つ)。末尾の空白は比べない。
    """
    kept = {line.rstrip() for line in new.splitlines()}
    lost: list[str] = []
    for line in current.splitlines():
        text = line.rstrip()
        if text.strip() and text not in kept and text not in lost:
            lost.append(text)
    return lost
