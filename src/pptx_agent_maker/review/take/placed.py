"""Taking an edit of a `compose` page back into its declaration, by where each shape stands.

呼ぶのは `apply.py`。**図形の名前は、その図形を描いたマスの宣言の木の道を持つ** (= `pam:card:rows.0.cells.1:12` の
`rows.0.cells.1`)。元の版と手直し版の図形を名前の並びで結び、直った図形ごとに、その道が指すマスの宣言の中だけで直す:

- **文** ― 宣言の値と丸ごと一致する文はその値を、複数行の本文の 1 行はその値の中の 1 行を、整形した数 (= `1,234`) は
  その数を、同じ書式で読める数に戻す。マスの中の入れ物と重ねた物は、それぞれの道を持つので、探す範囲に入れない
- **絵** ― マスの `figure` の鍵を、取り込んだ新しい素材の名前に
- **グラフの数** ― マスの `chart.series[N].values` を
- **重ねた部品の位置と大きさ** ― 重ねた部品の `at`・`width`・`height` を、下の部品が描いた枠に対する割合に

色・線・書式のような、宣言が持たない所が違う図形、名前の並びが違う頁 (= 図形を足した・消した・並べ替えた)、
宣言の中に直す先が 1 つに決まらない文は、取り込まない (= None。頁は今まで通り、人が整えた版を正にする)。
書いた結果が直した版と同じに焼けるかは、呼ぶ側 (`apply.py`) が焼き直して確かめる。

⚠ **型で書いた頁 (`flow`・`agenda` など) では、道は型が展開した後の木の道で、書いた人の宣言と対応しない。**
ここは `compose` で書いた頁だけを受ける。
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Callable

from ...layout.parts.elements import LAYERS_KEY, name_tag
from .drawn import DrawnShape

#: 文を探す時に読まない鍵 (= 文でない言葉の値)
_NOT_WORDS = frozenset({"id", "tone", "kind", "type", "align", "valign", "at", "from", "to"})
#: 中のマスを持つ鍵 (= 中のマスは自分の道を持つので、外のマスの文を探す時に入らない)
_INNER_CELLS = frozenset({"rows", "cells", LAYERS_KEY})
#: 表を持つ鍵 (= 表のセルに部品を書いた物は、自分の道を持つ)
TABLE_KEY = "table"
#: 文の中の数 (= 桁区切りと小数点を含む)
_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
#: 割合の桁数を、小さい方から試す範囲 (= 1 EMU の違いが出ない最初の桁を取る)
_SHARE_DIGITS = range(2, 10)
#: 重ねた部品の道の、重ねた部品までの部分 (= `….layers.0`)
_LAYER_END = re.compile(rf"^(.*\.{LAYERS_KEY}\.\d+)(?:\..*)?$")
#: 系列の値の並びが、`chart_part` の系列の組の何番目か (= 名・項目・数の順)
_VALUES_AT = 2


@dataclass(frozen=True)
class Placed:
    """A page's declaration with the edits written in, what kinds of edit they were, and the words that stand outside any cell."""

    page: dict
    how: str
    #: 宣言のマスに結べない文 (= 頁の題・足跡など。位置が空の図形の直し)。呼ぶ側が、頁の宣言の中の 1 か所を探す
    loose: tuple[tuple[str, str], ...]


def place_edit(raw: dict, old: tuple[DrawnShape, ...], new: tuple[DrawnShape, ...],
               keep_picture: Callable[[bytes, str], str]) -> Placed | None:
    """The declaration of a `compose` page with every difference of `new` from `old` written into the cells that drew it; None when one cannot be."""
    if raw.get("type") != "compose" or [shape.name for shape in old] != [shape.name for shape in new]:
        return None
    page = copy.deepcopy(raw)
    kinds: set[str] = set()
    loose: list[tuple[str, str]] = []
    moved: dict[str, list[tuple[DrawnShape, DrawnShape]]] = {}
    for was, now in zip(old, new):
        if was.body != now.body or len(was.texts) != len(now.texts):
            return None
        if was.box != now.box:
            if not name_tag(now.name) or not name_tag(now.name).laid_over:
                return None
            moved.setdefault(_layer_of(now.where), []).append((was, now))
        changed = [(a, b) for a, b in zip(was.texts, now.texts) if a != b]
        if changed:
            kinds.add("words")
            if not now.where:
                loose.extend(changed)
            elif not _write_words(_cell(page, now.where), changed):
                return None
        if was.blob != now.blob:
            kinds.add("pictures")
            cell = _cell(page, now.where) if now.where else None
            if not isinstance(cell, dict) or not isinstance(cell.get("figure"), str):
                return None
            cell["figure"] = keep_picture(now.blob, now.media)
        if was.chart != now.chart:
            kinds.add("charts")
            cell = _cell(page, now.where) if now.where else None
            if not _write_series(cell, was.chart, now.chart):
                return None
    for layer, shapes in moved.items():
        kinds.add("layers")
        if not _write_layer(page, layer, old, new, shapes):
            return None
    if not kinds:
        return None
    return Placed(page, "+".join(sorted(kinds)), tuple(loose))


def set_once(raw: dict, before: str, after: str) -> bool:
    """Swap `before` for `after` where it is the whole of one value anywhere in the declaration, once."""
    found = []

    def walk(holder, key):
        value = holder[key]
        if isinstance(value, str) and value == before:
            found.append((holder, key))
        elif isinstance(value, list):
            for index in range(len(value)):
                walk(value, index)
        elif isinstance(value, dict):
            for inner in value:
                walk(value, inner)

    for key in raw:
        if key not in ("kind", "replace", "why", "recipe", "fill"):
            walk(raw, key)
    if len(found) != 1:
        return False
    holder, key = found[0]
    holder[key] = after
    return True


def _cell(page: dict, where: str):
    """The cell of the declaration a path leads to (= keys of tables, numbers of lists), None when the declaration has no such place."""
    node = page
    for step in where.split("."):
        if isinstance(node, dict) and step in node:
            node = node[step]
        elif isinstance(node, list) and step.isdigit() and int(step) < len(node):
            node = node[int(step)]
        else:
            return None
    return node


def _layer_of(where: str) -> str:
    """The path of the part laid over another that a shape belongs to (= the path up to `layers.N`)."""
    return _LAYER_END.match(where).group(1)


# -- words --


def _write_words(cell, changed: list[tuple[str, str]]) -> bool:
    """Write each change of words into the cell's own values (= not the cells in it), whole value, line or number."""
    if not isinstance(cell, (dict, list)):
        return False
    return all(_write_one(cell, before, after) for before, after in changed)


def _leaves(node, holder=None, key=None):
    """The (holder, key, value) of every value of a cell that is words or a number, but not what a cell inside it holds.

    表の宣言 (`table`) の中の表のセルの部品 (= 表のどの行・列に入るかで自分の道を持つ) は、表の文を探す時に入らない。
    """
    if isinstance(node, dict):
        for inner, value in node.items():
            if inner not in _NOT_WORDS and inner not in _INNER_CELLS:
                yield from _leaves(value, node, inner)
    elif isinstance(node, list):
        for number, value in enumerate(node):
            if not (key == TABLE_KEY and isinstance(value, dict)):
                yield from _leaves(value, node, number if not isinstance(value, (dict, list)) else key)
    elif isinstance(node, (str, int, float)) and not isinstance(node, bool):
        yield holder, key, node


def _write_one(cell, before: str, after: str) -> bool:
    leaves = list(_leaves(cell))
    whole = [(holder, key) for holder, key, value in leaves if isinstance(value, str) and value == before]
    if len(whole) == 1:
        whole[0][0][whole[0][1]] = after
        return True
    if whole:
        return False
    lined = [(holder, key, value.split("\n")) for holder, key, value in leaves
             if isinstance(value, str) and "\n" in value and before in value.split("\n")]
    if len(lined) == 1 and lined[0][2].count(before) == 1:
        holder, key, lines = lined[0]
        lines[lines.index(before)] = after
        holder[key] = "\n".join(lines)
        return True
    if lined:
        return False
    return _write_numbers(leaves, before, after)


def _write_numbers(leaves: list, before: str, after: str) -> bool:
    """Put the numbers `after` shows in place of those `before` showed, in the same format (= `1,234` stays thousands apart)."""
    shown, said = _NUMBER.findall(before), _NUMBER.findall(after)
    if not shown or len(shown) != len(said) or _NUMBER.sub("#", before) != _NUMBER.sub("#", after):
        return False
    for was, now in ((a, b) for a, b in zip(shown, said) if a != b):
        found = [(holder, key, value) for holder, key, value in leaves
                 if isinstance(value, (int, float)) and was in _renderings(value)]
        if len(found) != 1:
            return False
        holder, key, _value = found[0]
        number = _number_shown(now)
        if number is None or now not in _renderings(number, like=was):
            return False
        holder[key] = number
    return True


def _renderings(value, like: str | None = None) -> set[str]:
    """The ways a number is printed: plain, thousands apart, and to the places it is written to (= only the places `like` has, when given)."""
    if like is not None:
        places = [len(like.partition(".")[2])]
        return {f"{value:{separator}.{place}f}" for place in places for separator in (",", "")}
    shown = {str(value), f"{value:,}"}
    shown.update(f"{value:{separator}.{place}f}" for place in range(0, 4) for separator in (",", ""))
    return shown


def _number_shown(text: str):
    """The number a printed number stands for (= a whole number stays whole), None when it does not read as one."""
    plain = text.replace(",", "")
    try:
        return float(plain) if "." in plain else int(plain)
    except ValueError:
        return None


# -- the numbers of a chart --


def _write_series(cell, was: tuple, now: tuple) -> bool:
    """Write the numbers a chart now draws into the `values` of its series; the chart's other words and its items stay as they were."""
    if not was or not now or was[1] != now[1] or len(was[0]) != len(now[0]):
        return False
    series = cell.get("chart", {}).get("series") if isinstance(cell, dict) and isinstance(cell.get("chart"), dict) else None
    if not isinstance(series, list) or len(series) != len(now[0]):
        return False
    for written, before, after in zip(series, was[0], now[0]):
        if before[:_VALUES_AT] != after[:_VALUES_AT] or before[_VALUES_AT + 1:] != after[_VALUES_AT + 1:]:
            return False
        if before[_VALUES_AT] == after[_VALUES_AT]:
            continue
        values = [_number_shown(text) for text in after[_VALUES_AT]]
        if (not isinstance(written, dict) or not isinstance(written.get("values"), list)
                or len(written["values"]) != len(values) or None in values):
            return False
        written["values"] = values
    return True


# -- the position of a part laid over another --


def _write_layer(page: dict, layer: str, old: tuple[DrawnShape, ...], new: tuple[DrawnShape, ...],
                 moved: list[tuple[DrawnShape, DrawnShape]]) -> bool:
    """Write where a part laid over another now stands as shares of the frame the part under it drew (= `at`, `width`, `height`)."""
    written = _cell(page, layer)
    base = _cell(page, layer.rsplit(f".{LAYERS_KEY}.", 1)[0])
    if not isinstance(written, dict) or not isinstance(base, dict):
        return False
    frame = _frame(old, layer.rsplit(f".{LAYERS_KEY}.", 1)[0])
    was, now = _bound(old, layer), _bound(new, layer)
    if frame is None or was is None or now is None or frame[2] <= 0 or frame[3] <= 0:
        return False
    if (now[0], now[1]) != (was[0], was[1]):
        across, down = _share(now[0] - frame[0], frame[2]), _share(now[1] - frame[1], frame[3])
        if across is None or down is None or not 0 <= across <= 1 or not 0 <= down <= 1:
            return False
        written["at"] = [across, down]
    if now[2] != was[2]:
        share = _share(now[2], frame[2])
        if share is None or not 0 < share <= 1:
            return False
        written["width"] = share
    if now[3] != was[3]:
        share = _share(now[3], frame[3])
        if "height" not in written or share is None or not 0 < share <= 1:
            return False
        written["height"] = share
    return True


def _bound(shapes: tuple[DrawnShape, ...], layer: str) -> tuple[int, int, int, int] | None:
    """The box round every shape the part laid over another drew (= the shapes whose path is the layer's or runs on from it)."""
    boxes = [shape.box for shape in shapes if shape.box and (shape.where == layer or shape.where.startswith(f"{layer}."))]
    if not boxes:
        return None
    left, top = min(box[0] for box in boxes), min(box[1] for box in boxes)
    return left, top, max(box[0] + box[2] for box in boxes) - left, max(box[1] + box[3] for box in boxes) - top


def _frame(shapes: tuple[DrawnShape, ...], base: str) -> tuple[int, int, int, int] | None:
    """The box round what the part under a layer drew itself (= the shapes at its own path, not the cells inside it)."""
    return _bound(tuple(shape for shape in shapes if shape.where == base), base)


def _share(length: int, whole: int) -> float | None:
    """`length` as a share of `whole` written to the fewest digits that give `length` back (= None when it does not)."""
    for digits in _SHARE_DIGITS:
        share = round(length / whole, digits)
        if round(whole * share) == length:
            return share
    return None
