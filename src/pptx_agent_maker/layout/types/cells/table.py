"""A table in a cell, its columns split by the words in them or by `table_columns` (= the shares, one a column).

`table_columns` は、1 つの表を区切りごとに 2 つのマスに割った時に、上と下の列を揃える。

**本文の行のセルは、字の代わりに部品を 1 つ持てる** (= `{ figure = … }`・`{ chart = { …, bare = true } }`)。置ける
のは、幅から高さが決まる部品 (= 絵・要点・カード・声) と `bare` のグラフで、見出しの行・区切りの行・地の濃さを
言ったセルには置けない。部品を持つ表は `table_columns` を書く (= 列の幅を字の量で決めない。部品は字を持たない)。
行の高さは、その行の字の段数と、部品の高さの大きい方 (= 列の幅から左右の余白を除いた幅で測る)。部品はセルの
上に別の図形として重ね (= 印 `cell-part`。検査 `empty_cells` が空のセルと数えない)、部品の字がセルの地の上で
読めなければ、読める色に変える (= `Palette.words_on`)。

呼ぶのは組み方 (= `core/rows.py`) と、`board` のマス (= `cells/board.py`。字だけの表として読む)。
"""

from __future__ import annotations

import dataclasses
from types import MappingProxyType
from typing import NamedTuple

from ...geometry import Rect
from ...parts.elements import Chart, Fill, Text
from ...parts.page import Held, Page
from ...tokens import Theme, contrast, reading_floor
from ..bodies.chart.bars import read_plan
from ..core.part import PARTS, Part, PartTraits, Room
from ..core.read import Spec, only_keys, read_table, read_table_columns
from ..core.registry import PageTypeError
from ..core.rows import cell_fit, cell_height, cell_keys, cell_part, place_cell, tagged

#: 表のセルに置ける部品 (= 幅から高さが決まる部品。グラフは `bare` の物だけで、別に確かめる)
HELD_PARTS = ("figure", "points", "card", "voices")
#: 表のセルの部品が書けないキー (= 矢印と揃えの相手は頁のマスを指す。重ねる物は入れ子にしない)
HELD_REFUSED = ("id", "layers")
#: 字の部品の鍵 (= `{ text = … }` は字のセル。部品として数えない)
WORDS = "text"
#: 印と地の濃さのセルの鍵 (= 部品と一緒に書けない)
CELL_WORDS = ("harvey", "mark", "shade", "text")
#: `bare` のグラフが、セルの中で字の何行ぶんの高さを取るか (= 縦棒は棒と名前の 2 行。横棒は項目ごとに 1 行)
COLUMN_LINES = 2
#: 印を付ける図形の名前 (= 書き出しが `pam:cell-part:<番号>` と書く)
CELL_PART = "cell-part"


class TableRead(NamedTuple):
    """What a table cell read: its rows, the shares of its columns (= None when unwritten), and the parts its cells hold.

    `held` は部品を持つセル (= (行, 列) は 0 から) と、そのセルに書かれた物。
    """

    rows: list[list[str]]
    shares: tuple[float, ...] | None
    held: dict[tuple[int, int], dict]
    #: 値の列 (= 見出しの列を除く列) を同じ幅に割るか (= グラフが `align_to` でこの表に揃える)
    even: bool = False


class Table(Part):
    """A table the height of its rows, at the top of its cell unless `valign` says otherwise."""

    name = "table"
    keys = MappingProxyType({"table_columns": "belongs to a table"})
    traits = PartTraits(keeps_height=True)

    def read(self, spec: Spec, cell: dict, what: str) -> TableRead:
        written, held = cell["table"], {}
        if isinstance(written, list):
            written, held = _held_cells(written, what)
        rows = read_table(written, f"{what}: table", spec.asset)
        shares = read_table_columns(cell.get("table_columns"), rows, what)
        if held and shares is None:
            r, c = next(iter(held))
            raise PageTypeError(
                f"{_where(what, r, c)} holds a part, and a table whose cells hold parts gives its columns with "
                f"`table_columns` (= one share a column; a part has no words to measure a column by). A `board`'s "
                "cells hold words only")
        for (r, c), part_cell in held.items():
            _check_held(spec, part_cell, _where(what, r, c))
            rows[r][c] = Held()
        even = "id" in cell and _aligned_to(spec.data, str(cell["id"]))
        if even and shares is not None and len(set(shares[1:])) > 1:
            raise PageTypeError(
                f"{what}: table_columns gives the value columns {', '.join(f'{share:g}' for share in shares[1:])}, and "
                "a chart aligns its bars to this table (= `align_to`) — the columns after the first share alike, "
                f"as in table_columns = [{shares[0]:g}, {', '.join(['1'] * (len(shares) - 1))}]")
        return TableRead(rows, shares, held, even)

    def measure(self, page: Page, spec: Spec, read: TableRead, width: int, what: str) -> int | None:
        theme = page.theme
        widths = theme.column_widths(read.rows, width, _shares(theme, read, width))
        return theme.table_height(read.rows, widths, _held_heights(page, spec, read, widths, what))

    def draw(self, page: Page, spec: Spec, read: TableRead, rect: Rect, what: str, room: Room) -> Rect | None:
        s = page.theme.spacing
        shares = _shares(page.theme, read, room.stood.width)
        widths = page.theme.column_widths(read.rows, room.stood.width, shares)
        heights = _held_heights(page, spec, read, widths, what)
        laid = page.laid_table(room.stood, read.rows, shares=shares, held=heights or None, centre_values=read.even)
        for (r, c), part_cell in read.held.items():
            where = _where(what, r, c)
            inner = laid.cell(r, c).inset(x=s.cell_pad_x, y=s.cell_pad_y)
            first = len(page.elements)
            with tagged(page, CELL_PART):
                place_cell(page, spec, part_cell, inner, _natural(page, spec, part_cell, inner.width, where),
                           True, where, room.seen)
            _readable(page, first, laid.grounds[r])
        return room.stood


def value_columns(page: Page, spec: Spec, cell: dict, frame: Rect, what: str) -> list[tuple[int, int]]:
    """Where the value columns (= all but the heading column) of a table cell's table stand: (left, width) each.

    表の列にグラフの棒を揃える部品 (= `cells/chart.py` の `align_to`) が、表の描いた枠 `frame` から引く。列の幅は、
    表が自分を描く時と同じ数え方 (= 揃えの相手の表は値の列を同じ幅に割る)。
    """
    read = TABLE.read(spec, cell, what)
    widths = page.theme.column_widths(read.rows, frame.width, _shares(page.theme, read, frame.width))
    return [(frame.left + sum(widths[:index]), widths[index]) for index in range(1, len(widths))]


def _shares(theme: Theme, read: TableRead, width: int) -> tuple[float, ...] | None:
    """The shares the table is laid out by: as written, or, for a table a chart aligns to, its value columns alike.

    比を書いていない揃えの相手は、字の量で割った幅の見出しの列をそのままに、残りを等分する (= その幅を比にして
    渡す。比のとおりに割れば同じ幅に戻る)。比を書いた揃えの相手は、読む時に値の列の比が等しいことを確かめてある。
    """
    if read.shares is not None or not read.even:
        return read.shares
    return tuple(float(each) for each in theme.even_values(theme.column_widths(read.rows, width)))


def _aligned_to(written: object, cell_id: str) -> bool:
    """Whether a chart anywhere in the page as written aligns to the cell named `cell_id` (= `align_to`)."""
    if isinstance(written, dict):
        if "chart" in written and written.get("align_to") == cell_id:
            return True
        return any(_aligned_to(value, cell_id) for value in written.values())
    if isinstance(written, list):
        return any(_aligned_to(value, cell_id) for value in written)
    return False


def _where(what: str, row: int, column: int) -> str:
    """How a stop names a cell of the table (= row and column from 1, the way `read_table` names them)."""
    return f"{what}: table: row {row + 1}, column {column + 1}"


def _names_part(value: object) -> bool:
    """Whether a cell as written holds a part (= a dict naming one; `{ text = … }` is words, not the `text` part)."""
    return isinstance(value, dict) and any(name in value for name in PARTS if name != WORDS)


def _held_cells(rows: list, what: str) -> tuple[list, dict[tuple[int, int], dict]]:
    """The rows with each cell that holds a part set aside (= a dash in its place, read by `read_cell`), and those cells.

    見出しの行 (= 1 行目) と、字や印と一緒に部品を書いたセルはここで止める。区切りの行は字の行 (= `read_band` が
    部品の鍵を止める)。
    """
    kept, held = [], {}
    for r, row in enumerate(rows):
        if not isinstance(row, list):
            kept.append(row)
            continue
        cells = []
        for c, value in enumerate(row):
            if not _names_part(value):
                cells.append(value)
                continue
            where = _where(what, r, c)
            if r == 0:
                raise PageTypeError(f"{where}: the heading row holds words — a part stands in a cell of the rows "
                                    "under it")
            mixed = [key for key in CELL_WORDS if key in value]
            if mixed:
                raise PageTypeError(f"{where} writes {', '.join(f'`{key}`' for key in mixed)} with a part — a cell "
                                    "holds its words, a mark, or one part (= a shaded cell holds words)")
            held[(r, c)] = value
            cells.append("-")
        kept.append(cells)
    return kept, held


def _check_held(spec: Spec, cell: dict, where: str) -> None:
    """Stop a part a table cell cannot hold (= only parts whose height their width decides, and `bare` charts)."""
    for key in HELD_REFUSED:
        if key in cell:
            raise PageTypeError(f"{where}: a part in a table cell takes no `{key}` — arrows and `align_to` find the "
                                "cells of the page, and a part in a table holds nothing over it")
    only_keys(cell, set(cell_keys()), where)
    part = cell_part(cell, where)
    if part.name == "chart":
        written = cell["chart"]
        if not isinstance(written, dict) or written.get("bare") is not True:
            raise PageTypeError(f"{where}: a chart in a table cell is a `bare` one (= bars and their names alone; "
                                "the table says the numbers) — write `bare = true`")
        if "notes" in written:
            raise PageTypeError(f"{where}: a `bare` chart in a table cell takes no `notes` — each bar has one line "
                                "of the row; say it in a cell beside it")
        read_plan(spec, written, f"{where}, chart")
        return
    if part.name not in HELD_PARTS:
        raise PageTypeError(f"{where}: a {part.name} does not stand in a table cell — a cell holds one of "
                            f"{', '.join(HELD_PARTS)} or a `bare` chart (= a part whose height its width decides)")
    if part.inner_rows(cell):
        raise PageTypeError(f"{where}: a {part.name} in a table cell holds no `rows` — put the table in a `panel` "
                            "beside them instead")


def _held_heights(page: Page, spec: Spec, read: TableRead, widths: list[int], what: str) -> dict[tuple[int, int], int]:
    """The height of each part the table's cells hold, at its column's width less the cell's padding."""
    pad = 2 * page.theme.spacing.cell_pad_x
    return {(r, c): _part_height(page, spec, part_cell, max(widths[c] - pad, 1), _where(what, r, c))
            for (r, c), part_cell in read.held.items()}


def _part_height(page: Page, spec: Spec, cell: dict, width: int, where: str) -> int:
    """How tall a part in a table cell stands at `width`: its words (= `measure`), else its shape (= `fit`).

    `bare` のグラフは、縦棒が字の 2 行、横棒が項目ごとに 1 行と、グラフの上下の余白 (= `readable` が数える
    `gap_s` の 2 つ分)。
    """
    if "chart" in cell:
        theme = page.theme
        plan = read_plan(spec, cell["chart"], f"{where}, chart")
        lines = len(plan.categories) if plan.kind == "bar" else COLUMN_LINES
        return lines * theme.line_height() + 2 * theme.spacing.gap_s
    natural = cell_height(page, spec, cell, width, where)
    if natural is not None:
        return natural
    fitted = cell_fit(page, spec, cell, width, where)
    if fitted is None:
        raise PageTypeError(f"{where}: the height of this {cell_part(cell, where).name} cannot be told from its "
                            "width, and a table row takes its height from its cells — a figure without `marks`")
    return fitted


def _natural(page: Page, spec: Spec, cell: dict, width: int, where: str) -> int | None:
    """The height `place_cell` stands a part of its own words at (= None for one that takes its cell's height)."""
    return None if "chart" in cell else cell_height(page, spec, cell, width, where)


def _readable(page: Page, first: int, ground: str) -> None:
    """Give the words a part drew straight on its row's ground a colour that reads there (= `words_on`).

    部品が自分で敷いた地 (= カードの箱) の上の字は、その地で読む物なので変えない。字の色が既に読めれば、そのまま
    置く (= 説明の灰の字は灰のまま)。グラフは、項目の名前の色 (= `colour`) を見る。
    """
    palette = page.theme.palette
    drawn = page.elements[first:]
    for index, element in enumerate(drawn):
        if not isinstance(element, (Text, Chart)) or _on_own_ground(element.rect, drawn[:index]):
            continue
        bold = getattr(element, "bold", False)
        if contrast(element.colour, ground) < reading_floor(element.size, bold):
            page.elements[first + index] = dataclasses.replace(
                element, colour=palette.words_on(ground, element.size, bold))


def _on_own_ground(rect: Rect, below: list) -> bool:
    """Whether a box the part drew under these words holds their middle (= the words read on that box's ground)."""
    x, y = rect.left + rect.width // 2, rect.top + rect.height // 2
    return any(isinstance(element, Fill) and element.colour
               and element.rect.left <= x <= element.rect.right and element.rect.top <= y <= element.rect.bottom
               for element in below)


#: 揃えの相手の表を読む部品 (= `value_columns`。登録した物と同じ読み方)
TABLE = Table()
