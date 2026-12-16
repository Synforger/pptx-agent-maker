"""Blank cells in a table.

空欄は「値が無い」のか「埋め忘れた」のか読み手に区別が付かない。値が無いなら「―」を置く。
⚠ 合計行や見出しの余白は空でよいので、**行の先頭列が埋まっている行**だけを見る。
⚠ **意図して空けたセル (= `{ blank = true }`。書き出しが印を付ける) は数えない。**組んだ後に人が字を消したセルには印が無く、数える。
⚠ **部品を持つセルは数えない。**表のセルの部品 (= 絵・小さな棒) はセルの上に別の図形として重なり、セルの字は
空のまま。その図形 (= 名前の印が `cell-part`) が枠の内側に在るセルは、空欄ではない。
"""

from __future__ import annotations

import re
from pathlib import Path

from ...layout.parts.elements import name_tag
from .._internal.table_cells import table_cells
from ..finding import Finding
from ..._common.slide import Shape, read

NAME = "empty_cells"
#: 表のセルに重ねた部品の図形の印 (= 書き出しが名前の頭に `pam:cell-part:<位置>:<番号>` と書く)
CELL_PART = "cell-part"
SHAPE_NAME = re.compile(r'<p:cNvPr\b[^>]*\bname="([^"]*)"')


def run(deck: Path, config: dict | None = None) -> list[Finding]:
    findings: list[Finding] = []
    for page in read(deck):
        shapes = page.shapes()
        parts = [shape for shape in shapes if _tag(shape) == CELL_PART]
        for shape in shapes:
            rows: dict[int, list] = {}
            for cell in table_cells(shape):
                rows.setdefault(cell.row, []).append(cell)
            for row_number, row in ((r + 1, row) for r, row in rows.items()):
                if not row[0].words.strip():
                    continue
                for column, cell in enumerate(row[1:], start=2):
                    if (not cell.words.strip() and not cell.meant_blank
                            and not any(cell.covers(part) for part in parts)):
                        findings.append(Finding(
                            NAME, page.number, f"row {row_number} column {column} ({row[0].words[:20]!r})",
                            "blank cell — write a dash if there is no value"))
    return findings


def _tag(shape: Shape) -> str | None:
    """The label a shape's name starts with (= `name_tag`), or None for a shape no element names."""
    found = SHAPE_NAME.search(shape.xml)
    named = name_tag(found.group(1)) if found else None
    return named.label if named else None
