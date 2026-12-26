"""Two kinds of comma, or of full stop, in one deck (= told without stopping a build).

読点は「、」と「，」、句点は「。」と「．」の 2 通りがあり、1 つの資料で混ざると、写した所がそのまま見える。
読点と句点は別に数える (= 「，。」で揃えた資料は混ざっていない)。数字の直後の「，」「．」は、桁区切りと
番号なので数えない。言うのは資料で 1 行で、多い側と、少ない側の在る頁を言う。読むのは頁の字とグラフの中の
字で、絵の中の字は読まない。

止めないのは、引用や論文の題のように、元の表記のまま載せる字があるため。案件が `[checks] mixed_marks = false`
で外せる。
"""

from __future__ import annotations

import re
from pathlib import Path

from ..finding import Finding
from ..._common.slide import read

NAME = "mixed_marks"
STOPS = False
#: 混ざると言う組 (= 同じ役の 2 つの字)
PAIRS = (("、", "，"), ("。", "．"))

#: 桁区切りと番号の「，」「．」
_IN_A_NUMBER = re.compile(r"(?<=[0-9０-９])[，．]")


def _mixed(counts: list[tuple[int, int, int]]) -> str:
    """One pair's say: (page, how many of the first mark, how many of the second) over the deck (= "" for one kind)."""
    totals = sum(first for _page, first, _second in counts), sum(second for _page, _first, second in counts)
    return "" if not all(totals) else "second" if totals[1] <= totals[0] else "first"


def run(deck: Path, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    pages = [(page.number, _IN_A_NUMBER.sub("", "\n".join([*page.lines(), *page.chart_lines()]))) for page in read(deck)]
    said = []
    for pair in PAIRS:
        counts = [(number, words.count(pair[0]), words.count(pair[1])) for number, words in pages]
        fewer = _mixed(counts)
        if not fewer:
            continue
        index = 1 if fewer == "second" else 0
        where = [str(number) for number, *found in counts if found[index]]
        said.append(f"「{pair[1 - index]}」 is the usual mark and 「{pair[index]}」 stands on page {', '.join(where)}")
    if not said:
        return []
    return [Finding(NAME, 0, "the deck", f"{'; '.join(said)} — write one kind through a deck")]
