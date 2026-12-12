"""Type smaller than anyone can read from a seat.

⚠ 見るのは**実際に文字を持つ run** だけ (= 空の run の大きさは誰も読まない)。

下限は資料の使い方が決める (= `type_floor`)。自分の使い方を名指した頁は、その使い方の下限で見る
(= `type_floor_of`: 頁の番号 → 下限。映す資料の途中に挟んだ、読ませる大きさの 1 枚)。

グラフの中の字も見る。大きさは、題や軸の名前の run が書いた大きさと、軸・凡例・数の字の塊の既定 (= `c:txPr`)。
"""

from __future__ import annotations

from pathlib import Path

from ..finding import Finding
from ..._common.slide import read

NAME = "type_floor"
DEFAULT_FLOOR = 10.0


def run(deck: Path, config: dict | None = None) -> list[Finding]:
    deck_floor = float((config or {}).get("type_floor", DEFAULT_FLOOR))
    of_page = (config or {}).get("type_floor_of") or {}
    findings: list[Finding] = []
    for page in read(deck):
        floor = float(of_page.get(page.number, deck_floor))
        for shape in page.shapes():
            for size in shape.type_sizes():
                if size < floor:
                    label = (shape.texts() or [""])[0][:40]
                    findings.append(Finding(
                        NAME, page.number, f"{size:g}pt {label!r}",
                        f"below the {floor:g}pt floor — unreadable from a seat"))
        label = (page.chart_lines() or [""])[0][:40]
        findings.extend(Finding(NAME, page.number, f"{size:g}pt {label!r} (in a chart)",
                                f"below the {floor:g}pt floor — unreadable from a seat")
                        for size in page.chart_sizes() if size < floor)
    return findings
