"""A table whose grounds are deeper and paler against its numbers (= told without stopping a build).

表の地の濃さ (= `shade`) は、値の大小を言う。同じ列で、濃さが値と同じ向きの所と逆の向きの所が混ざるか、
同じ値に違う段が付いていれば、色から大小が読めない。列をまたいで比べるのは、表の全部のマスが同じ単位を
書いた時だけ (= 列ごとに量が違う表は、列の中で比べる)。大きいほど濃い列も、小さいほど濃い列 (= 小さいほど
良い量) も、列の中で向きが揃っていれば言わない。

止めないのは、濃さで量でなく良し悪しを言う表があるため。数として読めないマスは比べない。案件が
`[checks] shade_order = false` で外せる。
"""

from __future__ import annotations

import re
from itertools import combinations
from typing import TYPE_CHECKING

from .._internal.declared_walk import tables_of_keys
from ..finding import Finding

if TYPE_CHECKING:
    from ...layout.tokens import Theme
    from ...project.files.manifest import Manifest

NAME = "shade_order"
STOPS = False

#: 数と、その後ろの単位 (= 数の桁区切りは読み飛ばす)
_NUMBER = re.compile(r"^\s*([-+−]?\d[\d,]*(?:\.\d+)?)\s*([^\d\s]*)\s*$")


def _shaded(table: list) -> list[tuple[int, float, str, int]]:
    """(column, value, unit, level) of each body cell that writes a number and how deep its ground is."""
    found = []
    for row in table[1:]:
        if not isinstance(row, list):
            continue
        for column, cell in enumerate(row):
            if not (isinstance(cell, dict) and "shade" in cell and "text" in cell):
                continue
            number = _NUMBER.match(str(cell["text"]))
            if number:
                value = float(number.group(1).replace(",", "").replace("−", "-"))
                found.append((column, value, number.group(2), cell["shade"]))
    return found


def _against(cells: list[tuple[int, float, str, int]]) -> str:
    """What the grounds say against the numbers of these cells (= "" when they agree)."""
    rising = falling = False
    for (_c, value, _u, level), (_d, other, _v, other_level) in combinations(cells, 2):
        if value == other:
            if level != other_level:
                return f"{value:g} stands on {min(level, other_level)} and on {max(level, other_level)}"
            continue
        if level == other_level:
            continue
        if (value > other) == (level > other_level):
            rising = True
        else:
            falling = True
    return "a larger number stands deeper in one place and paler in another" if rising and falling else ""


def _table_against(table: list) -> str:
    cells = _shaded(table)
    units = {unit for _column, _value, unit, _level in cells}
    if len(units) == 1 and "" not in units:
        return _against(cells)
    for column in sorted({column for column, _value, _unit, _level in cells}):
        inside = [cell for cell in cells if cell[0] == column]
        if len({unit for _c, _v, unit, _l in inside}) == 1 and _against(inside):
            return f"in column {column + 1}, {_against(inside)}"
    return ""


def run(manifest: Manifest, theme: Theme | None = None, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    findings: list[Finding] = []
    for number, entry in enumerate(manifest.entries, start=1):
        if entry.kind != "declare":
            continue
        for written in tables_of_keys(entry.data):
            table = written.get("table")
            differ = _table_against(table) if isinstance(table, list) else ""
            if differ:
                findings.append(Finding(
                    NAME, number, str(entry.data.get("title", ""))[:60],
                    f"`shade` does not follow the numbers: {differ} — step the depth by the amount itself"))
                break
    return findings
