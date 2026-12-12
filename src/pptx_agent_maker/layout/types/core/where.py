"""Where in the declaration a cell stands: the path every element a part draws carries (= `rows.0.cells.1.panel.rows.0.cells.0`).

呼ぶのは `core/rows.py` の `place_cell` だけ。**道は、宣言の木のキーと番号を `.` でつないだ物** (= `:` を含まない。図形の名前の
区切りが `:`)。マスの dict を、頁の宣言の木の中で **object そのもの** で探す (= 同じ文のマスも別々に引ける)。木ごとの表は、
`Spec` が自分で持ち (= 初めて引く時に作る)、頁を組む間は作り直さない。頁が展開で組まれる型 (= `compose` の短縮形) では、展開した後の木の道。

**型をマスに書いた物 (= `flow = { stages = … }`) の中で描いた図形は、全部、その型を書いたマスの道を持つ。**中の型は自分の木
(= `cells/body.py` が作る `Spec`) で組まれ、その木の道は書いた人の宣言と対応しないので、外の木の道に直す。
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Iterator

from .read import Spec


@dataclass(frozen=True)
class _Home:
    """The declaration a cell is drawn from, and the path of the cell of that declaration that is being drawn."""

    data: dict
    where: str


#: 今描いているマスの、書いた人の宣言の木と道 (= 中に別の木で組む型があれば、その中の図形が外の道を持てるように)
_HOME: ContextVar[_Home | None] = ContextVar("where_home", default=None)


def cell_path(spec: Spec, cell: dict) -> str:
    """Where in `spec`'s declaration the cell stands (= keys of tables and numbers of lists, joined by `.`); empty for a cell it does not hold."""
    if not spec.paths:
        _walk(spec.data, "", spec.paths)
    return spec.paths.get(id(cell), "")


@contextmanager
def drawn_at(spec: Spec, cell: dict) -> Iterator[str]:
    """Tell what the cell being drawn stands at, for the elements its part draws (= the path to put on them).

    中の木 (= 型をマスに書いた物の `Spec`) のマスは、そのマスの中身を描く間、外のマスの道を持ち続ける。
    """
    home = _HOME.get()
    stood = home if home is not None and home.data is not spec.data else _Home(spec.data, cell_path(spec, cell))
    token = _HOME.set(stood)
    try:
        yield stood.where
    finally:
        _HOME.reset(token)


def _walk(node, path: str, found: dict[int, str]) -> None:
    if isinstance(node, dict):
        found.setdefault(id(node), path)
        for key, value in node.items():
            _walk(value, f"{path}.{key}" if path else str(key), found)
    elif isinstance(node, list):
        found.setdefault(id(node), path)
        for number, value in enumerate(node):
            _walk(value, f"{path}.{number}" if path else str(number), found)
