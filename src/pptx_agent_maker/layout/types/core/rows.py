"""How rows of cells (or cells on a grid) are laid out, each cell holding one part: the layout of `compose`.

段は上から下、マスは左から右に枠を割り、マスごとに部品の口 (= `core/part.py`) を呼んで測って置く。ここは部品の
名前を知らない。決まりの全体は `bodies/compose.py` の説明が持つ。

**止める文の前置き (= どの段のどのマスか) と、ValueError を PageTypeError に変えるのは、ここの `_said` 1 か所だけ。**
部品は前置きを付けない。

呼ぶのは頁の型 `compose` (= `stack`・`lay_grid`) と、中に段を持つ部品 (= `cells/rows.py`・`cells/panel.py` が
`stack`・`rows_height`・`bare` を、自分の高さで立つ部品が `standing` を)。
"""

from __future__ import annotations

import copy
from contextlib import contextmanager
from typing import Iterator

from ...geometry import Rect
from ...parts.page import Page, PageFullError
from .part import PARTS, Part, Room, held
from .read import Spec, only_keys, read_tone, read_weight
from .registry import PageTypeError
from .stack import spread

#: 部品がマスより低い時に、マスの中で縦に置く位置 (= `valign`。書かなければ上端)
VALIGNS = ("top", "middle", "bottom")
#: 部品のほかにマスが書けるキー (= 矢印の名前と縦の位置。段のマスは `weight` を、格子のマスは `at`・`span` を書き足せる)
CELL_OWN_KEYS = ("valign", "id")
#: 格子の頁の `grid` が読むキー (= 列と行の幅と高さの比)
GRID_KEYS = ("columns", "rows")
#: 格子のマスの中身を、覆う範囲の四方から内側へ寄せる幅 (= 使い方の `gap_m` に対する比。隣り合う箱の間は、この幅の
#: 2 つ分と列や行の間になる。背景は覆う範囲いっぱいのまま)
GRID_INSET = 1 / 2
#: 入らずに止まった格子の、入る列の比を探す時に、1 つのマスが入る最小の幅を挟み込む回数 (= 本体の幅の 1 / 2 ** 8 まで
#: 狭める。比は小数 1 桁で言うので、これより細かくは要らない)
GRID_SEARCH_STEPS = 8
#: 探す時に、マス 1 つを頁の写しに置いてみる回数の上限 (= マス 1 つにつき `GRID_SEARCH_STEPS` と、今の幅・本体の幅での
#: 2 回。これを超える数のマスを持つ頁では探さず、止まる文をそのまま出す)
GRID_PROBE_LIMIT = 800
#: 見つけた比で頁を組み直して確かめる時に、マスごとの最小の幅へ足す余裕 (= 本体の幅に対する比)。比を小数 1 桁に丸めると
#: ぎりぎりのマスが入らなくなるので、入らなければ次の余裕で組み直す。この並びの長さが組み直しの回数の上限
GRID_SEARCH_MARGINS = (0.0, 0.005, 0.01, 0.02)
#: 今の幅で入るマスを、探す時にどこまで狭めてよいか (= 書いた幅に対する比)。入るというだけで狭めると、隣のマスに
#: 幅を渡して 0.2 のような列になる。これより狭くしないと入らない頁は「入る比が無い」と言う
GRID_KEEP_SHARE = 0.5
#: 背景が読むキー (= 覆う範囲と、地の色の役)
BACKDROP_KEYS = ("at", "span", "tone")
#: 背景が地の色を言わない時の役 (= 薄い地。箱が載る背景なので、意味を持たない地)
BACKDROP_TONE = "band"


def cell_keys() -> frozenset[str]:
    """The keys a cell may write: the name of every part, the keys each part reads, and the cell's own."""
    return frozenset({*CELL_OWN_KEYS, *PARTS, *(key for part in PARTS.values() for key in part.keys)})


def stack(page: Page, spec: Spec, rows, area: Rect, where: str, seen: list) -> None:
    """Lay rows down inside `area`: natural rows at their own height, the rest sharing what is left."""
    gap = page.theme.spacing.gap_y
    laid = _measure(page, spec, rows, area.width, where)
    fixed = sum(height for _row, _cells, height, _weight, _g in laid if height is not None)
    shares = sum(weight for _row, _cells, height, weight, _g in laid if height is None)
    left_over = area.height - fixed - gap * (len(laid) - 1)
    if left_over < 0 or (shares and left_over <= 0):
        raise PageFullError(
            f"{where}: the rows need {fixed + gap * (len(laid) - 1)} EMU of height before any "
            f"picture or diagram gets room, and there are {area.height} — fewer or shorter "
            "parts, or two pages; nothing will shrink")
    # 残りを取る段 (= 絵や型) が無ければ、カードを持つ段が残りを等しく受ける (= `weight` を書いた段は取る側)
    growing = sum(1 for _row, _cells, height, _weight, grows in laid if grows and height is not None)
    more = iter(spread(left_over, growing) if growing else [])
    top = area.top
    for number, (row, cells, height, weight, grows) in enumerate(laid, start=1):
        if height is None:
            tall = int(left_over * weight / shares)
        else:
            tall = height + (next(more) if grows and not shares else 0)
        # 入れ物と並ぶカードは、字を入れ物の見出しと同じ上端から置く (= 見出しどうしが同じ高さに並ぶ)
        by_panel = any(held(cell).traits.aligns_beside for cell, _column, _natural in cells)
        for index, (cell, column, natural) in enumerate(cells, start=1):
            rect = Rect(area.left + column.left, top, column.width, tall)
            what = f"{where}: row {number}, cell {index}"
            at = len(seen)
            seen.append((str(cell["id"]) if "id" in cell else None, rect, _blank(spec, cell, what), rect))
            try:
                drawn = _place(page, spec, cell, rect, natural, height is not None, what, seen, by_panel=by_panel)
            except PageFullError as reason:
                if height is not None or not fixed:
                    raise
                # 中で足りなくなった時、書く人が動かせるのは、この段の外で高さを取っている段の方
                raise PageFullError(
                    f"{reason} (= {where}: row {number} shares the {left_over} EMU the other rows leave of "
                    f"{area.height}, and they take {fixed} — shorter rows beside it give it more)") from reason
            if drawn is not None:
                seen[at] = _drawn(seen[at], drawn, cell)
        top += tall + gap


def rows_height(page: Page, spec: Spec, rows, width: int, where: str) -> int | None:
    """How tall rows are for their own words, the gaps between them counted; None when one of them shares the rest."""
    laid = _measure(page, spec, rows, width, where)
    if any(height is None for _row, _cells, height, _weight, _g in laid):
        return None
    return sum(height for _r, _c, height, _w, _g in laid) + page.theme.spacing.gap_y * (len(laid) - 1)


def bare(spec: Spec, rows, where: str) -> str:
    """The first part under these rows that would stand straight on the ground of the box above it (= '' for none).

    入れ子の段は下まで見る。自分の地を持つ部品 (= カード・入れ物) の中は、その箱の地の上なので見ない。
    """
    for number, row in enumerate(rows, start=1):
        for index, cell in enumerate(row["cells"], start=1):
            what = f"{where}: row {number}, cell {index}"
            part = held(cell)
            if part.own_ground(part.read(spec, cell, what)):
                continue
            inner = part.inner_rows(cell)
            if inner:
                found = bare(spec, inner, what)
                if found:
                    return found
                continue
            return part.traits.called_bare or part.name
    return ""


def standing(rect: Rect, height: int, valign: str) -> Rect:
    """Where in its cell `rect` a part `height` tall stands: at the top, in the middle or at the bottom (= `valign`)."""
    spare = rect.height - height                  # 部品がマスより低い時の余り (= マスの高さを使い切る時は 0)
    return Rect(rect.left, rect.top + {"top": 0, "middle": spare // 2, "bottom": spare}[valign], rect.width, height)


def lay_grid(page: Page, spec: Spec, area: Rect, seen: list) -> None:
    """Cells on a grid of columns and rows, backdrops under them.

    列と行は本体を比で分け合い (= 間は `gap_x` と `gap_y`)、背景は覆う範囲いっぱいに置く。マスの中身 (= 箱・文字・表・
    凡例のどれも) は、覆う範囲の四方から同じ幅 (= `gap_m` の `GRID_INSET`) だけ内側に置く。背景は箱より先に置く
    (= 下の層)。

    マスの中身が入らずに止まる時は、止まる文の終わりに、入る `columns` の比を 1 組添える (= `_columns_that_fit`)。
    """
    where = "compose"
    s = page.theme.spacing
    inset = round(s.gap_m * GRID_INSET)
    widths, heights = _read_grid(spec.get("grid"), where)
    try:
        across = area.columns(widths, gap=s.gap_x)
        down = area.rows(heights, gap=s.gap_y)
    except ValueError as reason:
        raise PageFullError(f"{where}: the grid is {len(widths)} columns by {len(heights)} rows, and the gaps between "
                            f"them are wider than the {area.width} x {area.height} EMU of the body — fewer columns "
                            "or rows; nothing will shrink") from reason
    backdrops = _listed(spec.get("backdrops"), "backdrops", where)
    cells = _listed(spec.get("cells"), "cells", where)
    if not cells:
        raise PageTypeError(f"{where}: `cells` is empty — write at least one [[cells]]")
    try:
        _lay(page, spec, (across, down), backdrops, cells, inset, seen)
    except PageFullError as reason:
        raise PageFullError(f"{reason}{_columns_that_fit(page, spec, area, widths, down, backdrops, cells, inset)}") from reason


def _drawn(seen: tuple, drawn: Rect, cell: dict) -> tuple:
    """A cell's entry once its part is drawn in `drawn`, a rect lower than the cell: where an arrow ends is the box drawn.

    矢印の端は、どの部品も描いた箱。矢印が通れない所 (= 障害) は、`obstacle_is_drawn` の部品 (= 入れ物) だけ描いた
    箱で、ほかの部品はマスのまま (= 中身のあるマスは、描いた所の外も塞ぐ。入れ物の余りは前から空きとして横切れる)。
    """
    name, cell_rect, blank, _ends = seen
    return (name, drawn if held(cell).traits.obstacle_is_drawn else cell_rect, blank, drawn)


def _lay(page: Page, spec: Spec, squares: tuple[list[Rect], list[Rect]], backdrops: list, cells: list, inset: int,
         seen: list) -> None:
    """The backdrops, then the cells, on the squares of a grid (= the columns and the rows, as rects)."""
    where = "compose"
    across, down = squares
    covered: dict[tuple[int, int], str] = {}
    rects = []
    for number, backdrop in enumerate(backdrops, start=1):
        what = f"{where}: backdrop {number}"
        only_keys(backdrop, set(BACKDROP_KEYS), what)
        first, last = _span_of(backdrop, len(down), len(across), what)
        _cover(covered, first, last, what)
        rects.append((_frame(across, down, first, last), read_tone(spec, backdrop, what, BACKDROP_TONE)))
    for rect, tone in rects:
        page.backdrop(rect, tone)
    covered = {}
    for number, cell in enumerate(cells, start=1):
        what = f"{where}: cell {number}"
        only_keys(cell, {"at", "span", *cell_keys()}, what)
        first, last = _span_of(cell, len(down), len(across), what)
        _cover(covered, first, last, what)
        try:
            rect = _frame(across, down, first, last).inset(inset)
        except ValueError as reason:
            raise PageFullError(f"{what}: the squares it covers are too small to keep {inset} EMU round what stands "
                                "in them — fewer rows or columns, or a larger share for them; nothing will "
                                "shrink") from reason
        natural = _natural(page, spec, cell, rect.width, what)
        at = len(seen)
        seen.append((str(cell["id"]) if "id" in cell else None, rect, _blank(spec, cell, what), rect))
        # 格子のカードは字を箱の上端から置く (= 行をまたぐカードと 1 行のカードで箱の高さが違い、縦の中央に
        # 置くと、同じ行から始まるカードの見出しの上端がずれる)
        drawn = _place(page, spec, cell, rect, natural, True, what, seen, by_panel=True)
        if drawn is not None:
            seen[at] = _drawn(seen[at], drawn, cell)


def _columns_that_fit(page: Page, spec: Spec, area: Rect, written: list[float], down: list[Rect], backdrops: list,
                      cells: list, inset: int) -> str:
    """The end of the words a grid stops with: the columns that make it fit, or that no columns do (= '' for neither).

    入らないマスが 1 つでもあれば、どのマスもそれぞれ入る最小の幅を測り、書いた比に近いまま全部の幅を満たす列の比を
    作る。作った比は頁の写しで組み直して入ることを確かめてから言う (= 確かめていない比は出さない)。行の比は変えない。
    マスの数が `GRID_PROBE_LIMIT` で測れない頁と、マスそのものの書き間違いがある頁では、何も足さない。
    """
    if len(cells) * (GRID_SEARCH_STEPS + 2) > GRID_PROBE_LIMIT:
        return ""
    try:
        shares = _fitting_shares(page, spec, area, written, down, backdrops, cells, inset)
    except PageTypeError:
        return ""
    if shares is None:
        return (" — no ratio of the columns makes everything fit (= with no cell less than half as wide as written); "
                "the rows, the words, or what stands in the cells have to change")
    return f" — columns = [{', '.join(f'{share:g}' for share in shares)}] fits"


def _fitting_shares(page: Page, spec: Spec, area: Rect, written: list[float], down: list[Rect], backdrops: list,
                    cells: list, inset: int) -> list[float] | None:
    """Shares of the columns, to one decimal and in the sum of the written ones, that the grid is built with; None when none is found."""
    gap = page.theme.spacing.gap_x
    across = area.columns(written, gap=gap)
    total = sum(column.width for column in across)
    base = [column.width for column in across]
    needs = []
    for number, cell in enumerate(cells, start=1):
        what = f"compose: cell {number}"
        first, last = _span_of(cell, len(down), len(across), what)
        try:
            height = _frame(across, down, first, last).inset(inset).height
        except ValueError:
            return None                           # 行が低すぎて余白が取れない: 列の比では直らない
        gaps = gap * (last[1] - first[1])
        spanned = sum(base[first[1]:last[1] + 1]) + gaps
        least = _least_width(page, spec, cell, spanned - 2 * inset, height, area.width - 2 * inset, what)
        if least is None:
            return None
        needs.append((first[1], last[1], least + 2 * inset - gaps))
    for margin in GRID_SEARCH_MARGINS:
        widths = _widths_near(base, [(first, last, need + round(margin * total)) for first, last, need in needs])
        if widths is None:
            return None
        shares = [max(round(width / total * sum(written), 1), 0.1) for width in widths]
        try:
            squares = (area.columns(shares, gap=gap), down)
            _lay(_scratch(page), spec, squares, backdrops, cells, inset, [])
        except PageFullError:
            continue
        return shares
    return None


def _least_width(page: Page, spec: Spec, cell: dict, width: int, height: int, wide: int, what: str) -> int | None:
    """The narrowest a cell can be and still fit, kept to a row `height` tall; None when even the whole body `wide` is too narrow.

    幅が狭くなって入らなくなるのは字を折る部品 (= `narrows`) だけなので、それ以外は今の幅 `width` を、縮めずに要る
    幅とする。入る幅と入らない幅で挟み込む (= 幅が広いほど入りやすいとして)。今の幅で入るマスは `GRID_KEEP_SHARE`
    までしか狭めない。
    """
    if not _part(cell, what).traits.narrows:
        return width

    def fits(at: int) -> bool:
        return _fits(page, spec, cell, Rect(0, 0, at, height), what)

    if fits(width):
        low, high = round(width * GRID_KEEP_SHARE), width
        if fits(low):
            return low
    elif fits(wide):
        low, high = width, wide
    else:
        return None
    for _ in range(GRID_SEARCH_STEPS):
        middle = (low + high) // 2
        low, high = (low, middle) if fits(middle) else (middle, high)
    return high


def _fits(page: Page, spec: Spec, cell: dict, rect: Rect, what: str) -> bool:
    """Whether a cell's part is placed in that rect without stopping (= tried on a scratch copy of the page)."""
    trial = _scratch(page)
    try:
        _place(trial, spec, cell, rect, _natural(trial, spec, cell, rect.width, what), True, what, [], by_panel=True)
    except PageFullError:
        return False
    return True


def _scratch(page: Page) -> Page:
    """A copy of the page to try a layout on (= what is placed on it never reaches the page)."""
    copied = copy.copy(page)
    copied.elements = []
    return copied


def _widths_near(written: list[int], needs: list[tuple[int, int, int]]) -> list[float] | None:
    """Widths of the columns that hold every need and are the nearest to the written ones; None when the body is too narrow.

    `needs` = (first column, last column, the width that span has to add up to). 足りない列は要る幅まで上げ、その
    ぶんは余裕のある列から、余裕に比例して取る (= 余裕の無い列は動かない)。複数の列をまたぐマスは、足りない
    ぶんをまたぐ列に今の幅の比で足す。一度満たした要りようは下げた幅で崩れない (= 下限として残る)ので、
    マスの数を超えて回らない。
    """
    floors = [0.0] * len(written)
    for _ in range(len(needs) + 1):
        widths = _shifted(written, floors)
        if widths is None:
            return None
        short = [(first, last, need - sum(widths[first:last + 1])) for first, last, need in needs
                 if sum(widths[first:last + 1]) < need]
        if not short:
            return widths
        for first, last, lack in short:
            held = sum(widths[first:last + 1])
            for column in range(first, last + 1):
                floors[column] = max(floors[column], widths[column] + lack * widths[column] / held)
    return None


def _shifted(written: list[int], floors: list[float]) -> list[float] | None:
    """The written widths with every column below its floor raised to it, the same width taken off the columns above theirs; None when they cannot."""
    raised = sum(max(floor - width, 0) for width, floor in zip(written, floors))
    slack = [max(width - floor, 0) for width, floor in zip(written, floors)]
    if raised > sum(slack) + 1e-6:
        return None
    if not raised:
        return [float(width) for width in written]
    return [floor if width < floor else width - raised * spare / sum(slack)
            for width, floor, spare in zip(written, floors, slack)]


def _read_grid(grid, where: str) -> tuple[list[float], list[float]]:
    """The shares the columns and the rows of a grid take: `{ columns = [1, 3], rows = [1, 1] }`."""
    what = f"{where}: grid"
    only_keys(grid, set(GRID_KEYS), what)
    shares = []
    for key in GRID_KEYS:
        written = grid.get(key)
        if not isinstance(written, list) or not written:
            raise PageTypeError(f"{what}: `{key}` is a list of shares, one for each of the {key} of the grid, "
                                f"as in {key} = [1, 1]")
        shares.append([read_weight({"weight": share}, f"{what}, {key}") for share in written])
    return shares[0], shares[1]


def _listed(written, key: str, where: str) -> list:
    """A list of tables a page writes (= `cells`, `backdrops`); nothing when it does not write it."""
    if written is None:
        return []
    if not isinstance(written, list):
        raise PageTypeError(f"{where}: `{key}` is a list of tables, written [[{key}]]")
    return written


def _span_of(item: dict, rows: int, columns: int, what: str) -> tuple[tuple[int, int], tuple[int, int]]:
    """The first and the last (row, column) a cell or a backdrop covers, from 0: `at = [row, column]`, `span = [rows, columns]`."""
    at = _pair(item, "at", None, what, "the row and the column of its top left corner, from 1, as in at = [1, 2]")
    span = _pair(item, "span", (1, 1), what, "how many rows and how many columns it covers, as in span = [2, 1] "
                 "(= 1 and 1 when left out)")
    last = (at[0] + span[0] - 2, at[1] + span[1] - 2)
    for number, (name, bound) in enumerate((("row", rows), ("column", columns))):
        if last[number] >= bound:
            raise PageTypeError(f"{what}: covers {name} {last[number] + 1}, and the grid has {bound} {name}s — "
                                f"`at` and `span` stay inside it")
    return (at[0] - 1, at[1] - 1), last


def _pair(item: dict, key: str, unsaid: tuple[int, int] | None, what: str, means: str) -> tuple[int, int]:
    """Two whole numbers from 1 (= `at`, `span`); `unsaid` when it is left out (= required when that is None)."""
    if key not in item:
        if unsaid is None:
            raise PageTypeError(f"{what} has no `{key}` — it is {means}")
        return unsaid
    written = item[key]
    if (not isinstance(written, list) or len(written) != 2
            or any(isinstance(number, bool) or not isinstance(number, int) or number < 1 for number in written)):
        raise PageTypeError(f"{what}: `{key}` is {means}, not {written!r}")
    return written[0], written[1]


def _cover(covered: dict, first: tuple[int, int], last: tuple[int, int], what: str) -> None:
    """Mark the squares of the grid a cell or a backdrop covers; refuse one that a cell of its kind covers already."""
    for row in range(first[0], last[0] + 1):
        for column in range(first[1], last[1] + 1):
            if (row, column) in covered:
                raise PageTypeError(f"{what} and {covered[(row, column)]} both cover row {row + 1}, column {column + 1} "
                                    "— a square of a grid is covered by one cell, and by one backdrop")
            covered[(row, column)] = what.removeprefix("compose: ")


def _frame(across: list[Rect], down: list[Rect], first: tuple[int, int], last: tuple[int, int]) -> Rect:
    """The rect from the top left of the first square to the bottom right of the last (= the gaps between them included)."""
    left, top = across[first[1]].left, down[first[0]].top
    return Rect(left, top, across[last[1]].right - left, down[last[0]].bottom - top)


def _blank(spec: Spec, cell: dict, what: str) -> bool:
    """Whether a cell holds nothing (= `text = ""`): space a link may cross, and words may stand over."""
    part = held(cell)
    return part.blank(part.read(spec, cell, what))


def _grows(page: Page, cell: dict) -> bool:
    """Whether a cell holds boxes that take the height their row has (= a part that fills its cell, or rows with one inside).

    頁の高さを使う資料 (= `box_height = "page"`) でだけ、カードと入れ物は字の分の高さで止まらない。
    """
    if page.theme.box_height != "page":
        return False
    part = held(cell)
    return part.traits.fills_cell or any(_grows(page, inner) for row in part.inner_rows(cell) for inner in row["cells"])


def _measure(page: Page, spec: Spec, rows, width: int, where: str):
    """Each row with its cells, the row's own height (None = it shares the rest), its share, and whether it grows."""
    if not isinstance(rows, list) or not rows:
        raise PageTypeError(f"{where}: `rows` is empty — write at least one [[…rows]] with its cells")
    gap = page.theme.spacing.gap_x
    laid = []
    for number, row in enumerate(rows, start=1):
        what = f"{where}: row {number}"
        only_keys(row, {"cells", "weight"}, what)
        cells = row.get("cells")
        if not isinstance(cells, list) or not cells:
            raise PageTypeError(f"{what} has no cells — write [[…cells]] under it, one per part")
        for index, cell in enumerate(cells, start=1):
            only_keys(cell, {"weight", *cell_keys()}, f"{what}, cell {index}")
        weights = [read_weight(cell, f"{what}, cell {index}") for index, cell in enumerate(cells, start=1)]
        columns = Rect(0, 0, width, 1).columns(weights, gap=gap)
        measured = [(cell, column, _natural(page, spec, cell, column.width, f"{what}, cell {index}"))
                    for index, (cell, column) in enumerate(zip(cells, columns), start=1)]
        shares = "weight" in row
        naturals = [natural for _cell, _column, natural in measured]
        height = None if shares or None in naturals else max(naturals)
        laid.append((row, measured, height, read_weight(row, what), any(_grows(page, cell) for cell in cells)))
    return laid


def _part(cell: dict, what: str) -> Part:
    """The one part a cell holds, refused when it writes a key another part reads or a `valign` it cannot take."""
    named = [part for part in PARTS.values() if part.name in cell]
    if not named:
        raise PageTypeError(f"{what} holds nothing — give it one of: {', '.join(PARTS)}")
    if len(named) > 1:
        raise PageTypeError(
            f"{what} holds {', '.join(part.name for part in named)} — one part per cell; put the others in cells beside it, "
            "or stack them in this cell with `rows` (= a part, then the next under it), or in a `panel` that holds them")
    part = named[0]
    for other in PARTS.values():
        for key, belongs in other.keys.items():
            if key in cell and other is not part:
                raise PageTypeError(f"{what}: `{key}` {belongs}, and this cell holds {part.name}")
    if "valign" in cell:
        if not part.traits.keeps_height:
            keeping = [name for name, each in PARTS.items() if each.traits.keeps_height]
            raise PageTypeError(f"{what}: `valign` places a part that keeps its own height ({', '.join(keeping)}) "
                                f"in its cell, and a {part.name} takes the height of its cell — there is nowhere to move it")
        if cell["valign"] not in VALIGNS:
            raise PageTypeError(
                f"{what}: `valign` is {' or '.join(repr(name) for name in VALIGNS)}, not {cell['valign']!r}")
    return part


def _natural(page: Page, spec: Spec, cell: dict, width: int, what: str) -> int | None:
    """How tall a cell is for its own words, or None when it takes whatever room it is given."""
    part = _part(cell, what)
    with _said(what, typed=False):
        return part.measure(page, spec, part.read(spec, cell, what), width, what)


def _place(page: Page, spec: Spec, cell: dict, rect: Rect, natural: int | None, own_row: bool,
           what: str, seen: list, *, by_panel: bool = False) -> Rect | None:
    """Put one cell's part in its rect; the box it is drawn in, where an arrow ends (= None when that is the cell itself).

    `own_row` は、段が中身の言葉ぶんの高さの段か (= その段のカードは段の高さに揃える)。
    `by_panel` は、同じ段に入れ物が在るか (= カードの字を、入れ物の見出しと同じ上端から置く)。
    残りを分け合う段では、自分の高さを持つ部品は自分の高さのまま上に寄る (= 頁の高さを配らない)。
    頁の高さを使う資料 (= `box_height = "page"`) では、カードと入れ物はどの段でも置かれたマスを使い切る。

    ⚠ **分け合う段が、自分の高さを持つ部品 (= `stops_short`) より低ければ止まる。**段の高さに切り詰めて置いていた
    間は、カードの字が箱からはみ出し、文章の枠は字より短かった。入れ子の段と表は、自分で同じことを言う。

    返す矩形は、矢印 (`links`) が付く箱 (= マスより低く描いた部品は、描いた箱。マスの余りに矢印を付けない)。
    """
    part = _part(cell, what)
    if natural is not None and natural > rect.height and part.traits.stops_short:
        raise PageFullError(
            f"{what}: this {part.name} needs {natural} EMU of height and its row has {rect.height} — "
            "give the row a larger `weight`, or take something off the page; nothing will shrink")
    fitted = rect if natural is None else standing(rect, min(natural, rect.height), cell.get("valign", "top"))
    with _said(what, typed=True):
        return part.draw(page, spec, part.read(spec, cell, what), rect, what, Room(own_row, by_panel, seen, fitted))


@contextmanager
def _said(what: str, *, typed: bool) -> Iterator[None]:
    """The words a part stops with, said from where its cell stands (= `what` in front, once).

    `typed` = 描く時。描き手の ValueError を PageTypeError にする (= 測る時は変えずにそのまま上げる)。
    """
    try:
        yield
    except (PageTypeError, PageFullError) as reason:
        if str(reason).startswith(what):
            raise
        raise type(reason)(f"{what}: {reason}") from reason
    except ValueError as reason:
        if not typed:
            raise
        raise PageTypeError(f"{what}: {reason}") from reason
