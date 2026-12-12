"""Siblings that were meant to line up and miss by a hair (= told without stopping a build: a small miss is for a person to look at and decide on).

宣言で組む頁は同じ枠から割るので揃う。**ずれるのは複製と輸入**で、手で並べた箱が 0.5 mm だけ
上下にずれたまま来る。1 mm 以上離れた端は、わざとずらした物とみなして言わない。

⚠ **比べるのは「揃うはずの組」だけ。**端どうしを全部比べると、帯の下に引いた線、箱の中の文字の
余白、大きさの違う印を中心で揃えた物まで当たる (= 見本の案件を宣言で組んだだけで 455 組当たった)。
揃うはずの組 = 同じ大きさの兄弟 ― 横に並び (= 左右に重ならず、上下に重なる) 高さが同じなら上端、
縦に積まれ (= 上下に重ならず、左右に重なる) 幅が同じなら左端。線のように細い物 (= 1 mm 未満) は外す。

⚠ **塗った箱の中の物と、頁の地に置いた物は兄弟ではない。**目次の右のカードの中の 1 行と、左の一覧の
1 行が、たまたま同じ高さで横に並んで当たった (= 列ごとに別の割り方で置いた物)。片方だけが箱 (= 字を
持たず、地を塗った図形) の中に在る組は比べない。どちらも箱の中に在る組 (= 並んだカード 2 枚の見出し) と、
どちらも地に在る組は、今までどおり比べる。

⚠ **大きさが違い、中心が揃っている組は、中心で揃えた物であって、上端の揃え損ねではない。**凡例は色見本を字の枠の
縦の中央に置く (= 一辺 0.4 cm の見本と、行間を詰めた案件の字の枠は 1 mm 未満しか違わず、「同じ大きさ」の組になって
上端が 0.16 mm ずれると言われた。見本と字の中心は 1 EMU も違わない)。中心の差が表示の桁で 0 で、高さ (縦に積むなら
幅) が表示の桁で違う組は比べない。大きさが同じ組の上端は、これまでどおり比べる。

閾値は 1 mm 未満のずれ (= 案件で外すなら `[checks] near_alignment = false`)。

⚠ **所見に出す桁で 0 になるずれは、揃っている。**絵が並ぶ頁で「0.00 mm ずれている」が 5 件出た (= EMU の
端数で数 EMU 違うだけ)。直す人が数字を見て直せないずれは言わない ― 下限は表示の桁 (`PLACES`) から決まる。
"""

from __future__ import annotations

import re
from pathlib import Path

from ..finding import Finding
from ..._common.slide import Shape, read

NAME = "near_alignment"
#: a hit is reported and ends neither `build` nor `check` with 1 (= `checks.stopping`)
STOPS = False
#: 1 mm = 36000 EMU (= これ未満のずれを「揃え損ね」、同じ大きさの差もこれ未満を「同じ」とみなす)
MM = 36000
#: 所見に出すずれの桁 (= mm の小数)。この桁で 0 になるずれは揃っているとみなす
PLACES = 2


def _shared(a0: int, a1: int, b0: int, b1: int) -> int:
    return max(0, min(a1, b1) - max(a0, b0))


def _centred(a_start: int, a_size: int, b_start: int, b_size: int) -> bool:
    """Whether two spans of different sizes share their middle (= set by the middle, not by an edge).

    Equal sizes are left to the edge: their middles differ exactly as their edges do.
    """
    return (round(abs(a_size - b_size) / MM, PLACES) > 0
            and round(abs(2 * a_start + a_size - 2 * b_start - b_size) / 2 / MM, PLACES) == 0)


def _miss(a: Shape, b: Shape) -> tuple[str, int] | None:
    """Which edge two siblings miss by, and by how much (EMU), or None."""
    if (not _shared(a.left, a.right, b.left, b.right) and _shared(a.top, a.bottom, b.top, b.bottom)
            and abs(a.height - b.height) < MM and not _centred(a.top, a.height, b.top, b.height)):
        return "top", abs(a.top - b.top)
    if (not _shared(a.top, a.bottom, b.top, b.bottom) and _shared(a.left, a.right, b.left, b.right)
            and abs(a.width - b.width) < MM and not _centred(a.left, a.width, b.left, b.width)):
        return "left", abs(a.left - b.left)
    return None


#: 図形の地の指定 (= 枠の線の中の `noFill` は地ではない)
_SHAPE_PROPERTIES = re.compile(r"<p:spPr\b.*?</p:spPr>", re.S)
_LINE = re.compile(r"<a:ln\b.*?(?:</a:ln>|/>)", re.S)


def _ground(shape: Shape) -> bool:
    """A box: a shape with no words whose ground is painted (= a card, a band)."""
    if shape.kind != "sp" or shape.texts():
        return False
    found = _SHAPE_PROPERTIES.search(shape.xml)
    return not found or "<a:noFill/>" not in _LINE.sub("", found.group(0))


def _lineage(shape: Shape, boxes: list[Shape]) -> tuple[int, ...]:
    """The boxes the shape sits inside, from the outermost in (= their places in `boxes`; () on the bare page)."""
    around = [(index, box) for index, box in enumerate(boxes) if box is not shape and box.left <= shape.left
              and box.top <= shape.top and shape.right <= box.right and shape.bottom <= box.bottom]
    return tuple(index for index, _box in sorted(around, key=lambda held: (-held[1].width * held[1].height, held[0])))


def _siblings(one: tuple[int, ...], other: tuple[int, ...]) -> bool:
    """Whether two shapes stand in the same box, or in boxes standing side by side in the same box (= one depth, one parent)."""
    return len(one) == len(other) and one[:-1] == other[:-1]


def run(deck: Path, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    findings: list[Finding] = []
    for page in read(deck):
        shapes = [shape for shape in page.shapes() if shape.width >= MM and shape.height >= MM]
        boxes = [shape for shape in shapes if _ground(shape)]
        lineage = {id(shape): _lineage(shape, boxes) for shape in shapes}
        for index, one in enumerate(shapes):
            for other in shapes[index + 1:]:
                if not _siblings(lineage[id(one)], lineage[id(other)]):
                    continue
                miss = _miss(one, other)
                if miss and round(miss[1] / MM, PLACES) > 0 and miss[1] < MM:
                    edge, by = miss
                    findings.append(Finding(
                        NAME, page.number,
                        f"{(one.texts() or [one.kind])[0][:30]!r} and {(other.texts() or [other.kind])[0][:30]!r}",
                        f"their {edge} edges miss by {by / MM:.{PLACES}f} mm — line them up"))
    return findings
