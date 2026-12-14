"""The words of one page, each with the place it stands in (= a shape's name; for a table, the row and column too).

`compare` が頁を場所ごとに突き合わせるための取り出し口。字は run ごとに取るが、**表のマスは段落の run をつないで 1 マス 1 つ**
にする (= マスの中の run の切れ方は人が直すたびに変わるので、run で比べるとマスの字が揃っているのに差が出る)。
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from xml.etree import ElementTree as ET

from ..._common.slide import BuiltSlide

_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
#: 名前を持つ図形 (= `p:cNvPr` の `name`)。図形の中の図形 (= 組にした図形の中身) も、それぞれ自分の名前で数える
SHAPES = frozenset(_P + tag for tag in ("sp", "pic", "graphicFrame", "cxnSp", "grpSp"))
#: 名前を書いていない図形に付ける名前
UNNAMED = "(unnamed shape)"


@dataclass(frozen=True)
class Group:
    """The words that stand in one place: a shape's runs in reading order, or one table cell as a single text.

    `key` は 2 つの版で同じ場所を指す印 (= 名前、同じ名前の何個目か、表なら行と列。表でなければ 0 と 0)。
    `place` は人に見せる呼び名で、2 個目からの同名の図形には `[2]` が付く。
    """

    key: tuple[str, int, int, int]
    place: str
    texts: tuple[str, ...]


def groups_of(slide: BuiltSlide) -> list[Group]:
    """Every place on the page that holds words, in the order the page draws them (= a cell is kept empty when it is)."""
    found: list[tuple[tuple[str, int, int, int], str, list[str]]] = []
    _walk(ET.fromstring(slide.xml.encode("utf-8")), None, Counter(), found)
    return [Group(key, place, tuple(texts)) for key, place, texts in found
            if texts and (key[2] or any(texts))]


def _walk(element: ET.Element, shape: list[str] | None, seen: Counter,
          found: list[tuple[tuple[str, int, int, int], str, list[str]]]) -> None:
    """Collect the words under `element` into the group of the shape they stand in."""
    if element.tag in SHAPES:
        name = _name_of(element)
        nth = seen[name]
        seen[name] += 1
        place = name if nth == 0 else f"{name} [{nth + 1}]"
        runs: list[str] = []
        found.append(((name, nth, 0, 0), place, runs))
        for child in element:
            _walk(child, runs, seen, found)
        return
    if element.tag == _A + "tbl":
        _table(element, found[-1] if found else None, found)
        return
    if element.tag == _A + "t" and shape is not None:
        shape.append(element.text or "")
        return
    for child in element:
        _walk(child, shape, seen, found)


def _table(table: ET.Element, owner: tuple[tuple[str, int, int, int], str, list[str]] | None,
           found: list[tuple[tuple[str, int, int, int], str, list[str]]]) -> None:
    """One group per cell of the table, numbered from 1 by row and column."""
    (name, nth, _, _), place = (owner[0], owner[1]) if owner else ((UNNAMED, 0, 0, 0), UNNAMED)
    for row, tr in enumerate(table.iterfind(f"{_A}tr"), start=1):
        for column, cell in enumerate(tr.iterfind(f"{_A}tc"), start=1):
            paragraphs = ["".join(t.text or "" for t in paragraph.iter(_A + "t"))
                          for paragraph in cell.iterfind(f"{_A}txBody/{_A}p")]
            found.append(((name, nth, row, column), f"{place} row {row}, col {column}", ["\n".join(paragraphs)]))


def _name_of(shape: ET.Element) -> str:
    """The name written on a shape (= `p:cNvPr` under its `nv…Pr`)."""
    described = shape.find(f"./*/{_P}cNvPr")
    return (described.get("name") if described is not None else None) or UNNAMED
