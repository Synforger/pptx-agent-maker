"""Where each cell of a table stands on the page, read from the table's XML: what the checks of words over a table read.

表のセルの矩形は、列の幅 (= `a:gridCol` の `w`) と行の高さ (= `a:tr` の `h`) を、枠の左上から足して出す。全部の
列をまたぐセル (= `gridSpan`) は、またいだ列の幅を持ち、またがれた側のセル (= `hMerge`・`vMerge`) は数えない。
書いた高さで数える (= PowerPoint が字の折れで行を伸ばした分は、焼いた絵でしか分からない)。

呼ぶのは、空のセルの検査 (= `rules/empty_cells.py`。部品の図形が上に在るセルを数えない) と、字の読みやすさの
検査 (= `rules/contrast.py`。表の上に置いた字の地をセルの塗りで読む)。
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from ...layout.parts.elements import BLANK_CELL
from ..._common.slide import Shape

COLUMN = re.compile(r'<a:gridCol\b[^>]*\bw="(\d+)"')
ROW = re.compile(r"<a:tr\b([^>]*)>(.*?)</a:tr>", re.S)
HEIGHT = re.compile(r'\bh="(\d+)"')
CELL = re.compile(r"<a:tc\b([^>]*)>(.*?)</a:tc>", re.S)
SPAN = re.compile(r'\bgridSpan="(\d+)"')
MERGED = re.compile(r'\b[hv]Merge="(?:1|true)"')
TEXT = re.compile(r"<a:t\b[^>]*(?<!/)>(.*?)</a:t>", re.S)


@dataclass(frozen=True)
class TableCell:
    """One cell of a table as it stands on the page: its row and column (= from 0), its rect, its XML and its words."""

    row: int
    column: int
    left: int
    top: int
    width: int
    height: int
    xml: str

    @property
    def words(self) -> str:
        return html.unescape("".join(TEXT.findall(self.xml)))

    @property
    def meant_blank(self) -> bool:
        """Whether the page left the cell empty on purpose (= the writer marked it `BLANK_CELL`)."""
        return BLANK_CELL in self.xml

    def holds(self, x: int, y: int) -> bool:
        """Whether a point of the page lies in the cell (= its edges included)."""
        return self.left <= x <= self.left + self.width and self.top <= y <= self.top + self.height

    def covers(self, shape: Shape) -> bool:
        """Whether a shape lies wholly inside the cell (= its edges included)."""
        return (self.left <= shape.left and shape.right <= self.left + self.width
                and self.top <= shape.top and shape.bottom <= self.top + self.height)


def table_cells(shape: Shape) -> list[TableCell]:
    """Every cell of a table frame, row by row (= empty for a frame that holds no table, such as a chart)."""
    widths = [int(width) for width in COLUMN.findall(shape.xml)]
    cells, top = [], shape.top
    for r, (row_attributes, row) in enumerate(ROW.findall(shape.xml)):
        tall = HEIGHT.search(row_attributes)
        height = int(tall.group(1)) if tall else 0
        left = shape.left
        for c, (attributes, body) in enumerate(CELL.findall(row)):
            span = SPAN.search(attributes)
            wide = sum(widths[c:c + (int(span.group(1)) if span else 1)])
            if not MERGED.search(attributes):
                cells.append(TableCell(r, c, left, top, wide, height, body))
            left += widths[c] if c < len(widths) else 0
        top += height
    return cells
