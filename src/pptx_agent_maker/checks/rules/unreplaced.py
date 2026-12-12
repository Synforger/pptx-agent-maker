"""Words the specimen left behind.

テンプレートを複製して差し替え忘れると、**前の週の文言がそのまま出る**。もっともらしく読めるので
目では気づけない。差し替えるはずだった語を宣言し、残っていれば止める。頁の字に加え、グラフの中の字 (= 題・軸の名前・項目名・系列名) も読む。
"""

from __future__ import annotations

from pathlib import Path

from ..finding import Finding
from ..._common.slide import read

NAME = "unreplaced"


def run(deck: Path, config: dict | None = None) -> list[Finding]:
    """`stale_words` は案件が宣言する (= 前の週の名前・版・日付など)。"""
    words = [w for w in (config or {}).get("stale_words", []) if w]
    if not words:
        return []
    findings: list[Finding] = []
    for page in read(deck):
        for text in [*page.texts(), *page.chart_lines()]:
            for word in words:
                if word in text:
                    findings.append(Finding(
                        NAME, page.number, text.strip()[:60],
                        f"still says {word!r} — the specimen's words were not replaced"))
                    break
    return findings
