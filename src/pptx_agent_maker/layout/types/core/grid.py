"""The cells of a grid laid out on its columns and rows: `lay_grid` (= the grid of a page), `lay_cells` (= a grid in a cell too).

列と行の割り方 (= 比・`"content"` の列と行・間の `gap`)、背景、マスの置き方、入らない時に添える入る列の比。段の組み方は `core/rows.py`。
"""

from __future__ import annotations

import copy

from ...geometry import Rect
from ...parts.page import Page, PageFullError
from .part import LaidCell
from .grid_squares import (cell_inset, frame_of, mark_cover, read_pair, span_of, squares_of, widths_near)
from .read import Spec, only_keys, read_tone, read_weight
from .registry import PageTypeError
from .row_keys import CONTENT, lay_columns, read_gap
from .rows import (BACKDROP_TONE, GRID_INSET, blank_cell, cell_fit, cell_height, cell_keys, cell_least, cell_part, drawn_entry,
                   grows_with_page, lay_layers, listed_items, place_cell, said_from)
from .shrink import bring_down
from .stack import spread

#: 格子の頁の `grid` が読むキー (= 列と行の幅と高さの比。`rows` は比の並びのほかに `"content"` を書ける)
GRID_KEYS = ("columns", "rows", "gap")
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
#: 格子の背景が読むキー (= 覆う範囲と、地の色の役)
BACKDROP_KEYS = ("at", "span", "tone")


def lay_grid(page: Page, spec: Spec, area: Rect, seen: list[LaidCell]) -> None:
    """The page's grid (= `grid`, `[[cells]]` and `[[backdrops]]` of a compose page), its cells kept off the edges."""
    inset = round(page.theme.spacing.gap_m * GRID_INSET)
    lay_cells(page, spec, spec.get("grid"), spec.get("cells"), spec.get("backdrops"), area, "compose",
              (inset, inset), seen)


def lay_cells(page: Page, spec: Spec, grid, cells, backdrops, area: Rect, where: str, insets: tuple[int, int],
              seen: list[LaidCell]) -> None:
    """Cells on a grid of columns and rows inside `area`, backdrops under them (= the page's grid, or one in a cell).

    列と行は `area` を比で分け合い (= 間は `gap_x` と `gap_y`)、背景は覆う範囲いっぱいに置く。マスの中身 (= 箱・文字・
    表・凡例のどれも) は、覆う範囲の四方から同じ幅だけ内側に置く。幅は `insets` の組 (= 背景の無い升だけを覆うマス、
    背景の有る升を 1 つでも覆うマス)。頁の格子はどちらも `gap_m` の `GRID_INSET`、マスの中の格子は背景の無い升で
    0 (= 外のマスが既に寄せている)、背景の有る升で `GRID_INSET` (= 背景の縁にカードの縁が付かない。段の背景と同じ)。
    背景は箱より先に置く (= 下の層)。止める文は `where` から言う。

    マスの中身が入らずに止まる時は、止まる文の終わりに、入る `columns` の比を 1 組添える (= `_columns_that_fit`)。

    `rows = "content"` の格子は、行の高さを比で割らず、その行に 1 行だけで立つマスの中身で決める (= 行ごとに
    一番高いマス。行をまたぐマスは決めない)。行は上から詰め、間は `gap_y`。
    """
    s = page.theme.spacing
    widths, heights, (gap_x, gap_y) = _read_grid(page, grid, where)
    backdrops = listed_items(backdrops, "backdrops", where)
    cells = listed_items(cells, "cells", where)
    if not cells:
        raise PageTypeError(f"{where}: `cells` is empty — write at least one [[cells]]")
    try:
        across = None if CONTENT in widths else area.columns(widths, gap=gap_x)
        down = [] if heights == CONTENT else area.rows(heights, gap=gap_y)
    except ValueError as reason:
        raise PageFullError(f"{where}: the grid is {len(widths)} columns by {'content' if heights == CONTENT else len(heights)} rows, and the gaps between "
                            f"them are wider than the {area.width} x {area.height} EMU of the body — fewer columns "
                            "or rows; nothing will shrink") from reason
    if across is None:
        across = _content_columns(page, spec, area, widths, heights, cells, backdrops, insets, gap_x, where)
    if heights == CONTENT:
        down = _content_rows(page, spec, area, across, backdrops, cells, insets, gap_y, where)
    try:
        _lay(page, spec, (across, down), backdrops, cells, insets, seen, where)
    except PageFullError as reason:
        raise PageFullError(
            f"{reason}{'' if CONTENT in widths else _columns_that_fit(page, spec, area, widths, down, backdrops, cells, insets, gap_x, where)}") from reason


def _lay(page: Page, spec: Spec, squares: tuple[list[Rect], list[Rect]], backdrops: list, cells: list,
         insets: tuple[int, int], seen: list[LaidCell], where: str) -> None:
    """The backdrops, then the cells, on the squares of a grid (= the columns and the rows, as rects)."""
    across, down = squares
    covered: dict[tuple[int, int], str] = {}
    rects = []
    for number, backdrop in enumerate(backdrops, start=1):
        what = f"{where}: backdrop {number}"
        only_keys(backdrop, set(BACKDROP_KEYS), what,
                  " `from` and `to` cover the rows of a page written in rows, not the squares of a grid")
        first, last = span_of(backdrop, len(down), len(across), what)
        mark_cover(covered, first, last, what, where)
        rects.append((frame_of(across, down, first, last), read_tone(spec, backdrop, what, BACKDROP_TONE)))
    for rect, tone in rects:
        page.backdrop(rect, tone)
    backed = set(covered)
    covered = {}
    for number, cell in enumerate(cells, start=1):
        what = f"{where}: cell {number}"
        only_keys(cell, {"at", "span", *cell_keys()}, what)
        first, last = span_of(cell, len(down), len(across), what)
        mark_cover(covered, first, last, what, where)
        inset = cell_inset(first, last, backed, insets)
        try:
            rect = frame_of(across, down, first, last).inset(inset)
        except ValueError as reason:
            raise PageFullError(f"{what}: the squares it covers are too small to keep {inset} EMU round what stands "
                                "in them — fewer rows or columns, or a larger share for them; nothing will "
                                "shrink") from reason
        natural = cell_height(page, spec, cell, rect.width, what)
        if natural is not None and cell_least(page, spec, cell, rect.width, what) is not None:
            natural = min(natural, rect.height)             # 詰められる部品は、行が詰めた高さで立つ
        at = len(seen)
        seen.append(LaidCell(str(cell["id"]) if "id" in cell else None, rect, blank_cell(spec, cell, what), rect))
        # 格子のカードは字を箱の上端から置く (= 行をまたぐカードと 1 行のカードで箱の高さが違い、縦の中央に
        # 置くと、同じ行から始まるカードの見出しの上端がずれる)
        drawn = place_cell(page, spec, cell, rect, natural, True, what, seen, by_panel=True)
        if drawn is not None:
            seen[at] = drawn_entry(seen[at], drawn, cell)
        if "layers" in cell:
            lay_layers(page, spec, cell, seen[at].drawn, what, seen)


def _columns_that_fit(page: Page, spec: Spec, area: Rect, written: list[float], down: list[Rect], backdrops: list,
                      cells: list, insets: tuple[int, int], gap: int, where: str) -> str:
    """The end of the words a grid stops with: the columns that make it fit, or that no columns do (= '' for neither).

    入らないマスが 1 つでもあれば、どのマスもそれぞれ入る最小の幅を測り、書いた比に近いまま全部の幅を満たす列の比を
    作る。作った比は頁の写しで組み直して入ることを確かめてから言う (= 確かめていない比は出さない)。行の比は変えない。
    マスの数が `GRID_PROBE_LIMIT` で測れない頁と、マスそのものの書き間違いがある頁では、何も足さない。
    """
    if len(cells) * (GRID_SEARCH_STEPS + 2) > GRID_PROBE_LIMIT:
        return ""
    try:
        shares = _fitting_shares(page, spec, area, written, down, backdrops, cells, insets, gap, where)
    except PageTypeError:
        return ""
    if shares is None:
        return (" — no ratio of the columns makes everything fit (= with no cell less than half as wide as written); "
                "the rows, the words, or what stands in the cells have to change")
    return f" — columns = [{', '.join(f'{share:g}' for share in shares)}] fits"


def _fitting_shares(page: Page, spec: Spec, area: Rect, written: list[float], down: list[Rect], backdrops: list,
                    cells: list, insets: tuple[int, int], gap: int, where: str) -> list[float] | None:
    """Shares of the columns, to one decimal and in the sum of the written ones, that the grid is built with; None when none is found."""
    across = area.columns(written, gap=gap)
    total = sum(column.width for column in across)
    base = [column.width for column in across]
    needs = []
    backed = {square for number, backdrop in enumerate(backdrops, start=1)
              for square in squares_of(*span_of(backdrop, len(down), len(across), f"{where}: backdrop {number}"))}
    for number, cell in enumerate(cells, start=1):
        what = f"{where}: cell {number}"
        first, last = span_of(cell, len(down), len(across), what)
        inset = cell_inset(first, last, backed, insets)
        try:
            height = frame_of(across, down, first, last).inset(inset).height
        except ValueError:
            return None                           # 行が低すぎて余白が取れない: 列の比では直らない
        gaps = gap * (last[1] - first[1])
        spanned = sum(base[first[1]:last[1] + 1]) + gaps
        least = _least_width(page, spec, cell, spanned - 2 * inset, height, area.width - 2 * inset, what)
        if least is None:
            return None
        needs.append((first[1], last[1], least + 2 * inset - gaps))
    for margin in GRID_SEARCH_MARGINS:
        widths = widths_near(base, [(first, last, need + round(margin * total)) for first, last, need in needs])
        if widths is None:
            return None
        shares = [max(round(width / total * sum(written), 1), 0.1) for width in widths]
        try:
            squares = (area.columns(shares, gap=gap), down)
            _lay(_scratch(page), spec, squares, backdrops, cells, insets, [], where)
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
    if not cell_part(cell, what).traits.narrows:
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
        place_cell(trial, spec, cell, rect, cell_height(trial, spec, cell, rect.width, what), True, what, [], by_panel=True)
    except PageFullError:
        return False
    return True


def _scratch(page: Page) -> Page:
    """A copy of the page to try a layout on (= what is placed on it never reaches the page)."""
    copied = copy.copy(page)
    copied.elements = []
    return copied


def _read_grid(page: Page, grid, where: str) -> tuple[list[float | str], list[float] | str, tuple[int, int]]:
    """The shares the columns and the rows of a grid take, and the gaps between them.

    `{ columns = [1, 3], rows = [1, 1], gap = "s" }`。行は `"content"` とも書ける。列は `"content"` を 1 つずつ書ける
    (= `columns = ["content", 1]`。その列は、1 列だけで立つマスの中の字の幅を取り、残りを比の列が分ける)。`gap` は列の間と行の間 (= 書かなければ
    使い方の `gap_x` と `gap_y`)。`"s"`・`"m"`・`"l"` 1 つなら両方、`["m", "s"]` なら (列の間, 行の間)。
    """
    what = f"{where}: grid"
    only_keys(grid, set(GRID_KEYS), what)
    shares = []
    for key in ("columns", "rows"):
        written = grid.get(key)
        if key == "rows" and written == CONTENT:
            shares.append(CONTENT)
            continue
        if not isinstance(written, list) or not written:
            raise PageTypeError(f"{what}: `{key}` is a list of shares, one for each of the {key} of the grid, "
                                f"as in {key} = [1, 1]" + (f", or \"{CONTENT}\" (= each row as tall as its cells)"
                                                           if key == "rows" else ""))
        shares.append([share if key == "columns" and share == CONTENT else read_weight({"weight": share}, f"{what}, {key}")
                       for share in written])
    if all(share == CONTENT for share in shares[0]):
        raise PageTypeError(f"{what}: `columns` is all \"{CONTENT}\" — a column takes the rest the others leave, so one is a share, as in columns = [\"{CONTENT}\", 1]")
    s = page.theme.spacing
    gaps = (s.gap_x, s.gap_y)
    if "gap" in grid:
        written = grid["gap"]
        pair = written if isinstance(written, list) else [written, written]
        if len(pair) != 2:
            raise PageTypeError(f"{what}: `gap` is one of 's', 'm', 'l', or a pair [across, down] of them, not {written!r}")
        gaps = tuple(read_gap(page, {"gap": each}, "gap", 0, what) for each in pair)
    return shares[0], shares[1], gaps


def _content_columns(page: Page, spec: Spec, area: Rect, widths: list, heights, cells: list, backdrops: list,
                     insets: tuple[int, int], gap: int, where: str) -> list[Rect]:
    """The columns of a grid some of which are as wide as their words (= `columns = ["content", 1]`).

    その列の幅は、1 列だけで立つマスの文章の、一番長い行の字の幅に、マスの寄せ幅を両側に足した物。残りの幅は、比の列が
    分け合う (= 比の列が無いなら、幅の合計は `area` に収まるだけ)。
    """
    count = len(heights) if heights != CONTENT else max(_last_row(cell, f"{where}: cell {number}")
                                                         for number, cell in enumerate(cells, start=1))
    backed = {square for number, backdrop in enumerate(backdrops, start=1)
              for square in squares_of(*span_of(backdrop, count, len(widths), f"{where}: backdrop {number}"))}
    taken: list[int | None] = [None if share != CONTENT else 0 for share in widths]
    for number, cell in enumerate(cells, start=1):
        what = f"{where}: cell {number}"
        first, last = span_of(cell, count, len(widths), what)
        if widths[first[1]] != CONTENT or first[1] != last[1]:
            continue
        part = cell_part(cell, what)
        with said_from(what, typed=False):
            wide = part.natural_width(page, spec, part.read(spec, cell, what), what)
        if wide is None:
            raise PageTypeError(f"{what}: a column of `\"{CONTENT}\"` takes the width of the words a text holds, and this "
                                f"cell holds a {part.name} — give the column a number, as in columns = [2, 1]")
        taken[first[1]] = max(taken[first[1]] or 0, wide + 2 * cell_inset(first, last, backed, insets))
    for column, share in enumerate(taken, start=1):
        if share == 0:
            raise PageTypeError(f"{where}: column {column} of the grid is \"{CONTENT}\" and no cell stands in it alone — "
                                "a column as wide as its words takes its width from the cells that fill it")
    columns = lay_columns(area.width, gap, [1.0 if share == CONTENT else float(share) for share in widths], taken, where)
    return [Rect(area.left + column.left, area.top, column.width, area.height) for column in columns]


def _content_rows(page: Page, spec: Spec, area: Rect, across: list[Rect], backdrops: list, cells: list,
                  insets: tuple[int, int], gap: int, where: str) -> list[Rect]:
    """The rows of a grid that is as tall as its cells (= `rows = "content"`): each as tall as its tallest cell that stands in it alone.

    マスの高さは、覆う範囲の幅から中身の言葉の高さで数え (= 残りを取る部品は、幅から決まる高さ)、四方の寄せ幅を足す。
    行をまたぐマスは行の高さを決めない (= またぐ行の合計に収まらなければ、置く時に止まる)。
    """
    s = page.theme.spacing
    count = max(_last_row(cell, f"{where}: cell {number}") for number, cell in enumerate(cells, start=1))
    backed = {square for number, backdrop in enumerate(backdrops, start=1)
              for square in squares_of(*span_of(backdrop, count, len(across), f"{where}: backdrop {number}"))}
    heights = [0] * count
    floors = [0] * count
    held = [False] * count
    brings = [False] * count
    grows = [False] * count
    for number, cell in enumerate(cells, start=1):
        what = f"{where}: cell {number}"
        only_keys(cell, {"at", "span", *cell_keys()}, what)
        first, last = span_of(cell, count, len(across), what)
        if first[0] != last[0]:
            continue
        inset = cell_inset(first, last, backed, insets)
        width = across[last[1]].right - across[first[1]].left - 2 * inset
        natural = cell_height(page, spec, cell, max(width, 1), what)
        low = cell_least(page, spec, cell, max(width, 1), what)
        brings[first[0]] = brings[first[0]] or low is not None
        grows[first[0]] = grows[first[0]] or (low is not None and grows_with_page(page, cell))
        if natural is None:
            natural = cell_fit(page, spec, cell, max(width, 1), what)
        if natural is None:
            raise PageTypeError(f"{what}: the height of this {cell_part(cell, what).name} cannot be told from its width, "
                                "and a grid whose rows are as tall as their cells (= `rows = \"content\"`) has no "
                                "rest to give it — give the grid its rows as shares, or put the part in a `card`")
        heights[first[0]] = max(heights[first[0]], natural + 2 * inset)
        floors[first[0]] = max(floors[first[0]], (natural if low is None else low) + 2 * inset)
        held[first[0]] = True
    for row, has in enumerate(held, start=1):
        if not has:
            raise PageTypeError(f"{where}: row {row} of the grid holds no cell that stands in it alone — a grid whose "
                                "rows are as tall as their cells takes each row's height from them, and a cell "
                                "across rows decides none")
    needs = sum(heights) + gap * (count - 1)
    if needs > area.height and any(brings):
        # 中の絵を詰められるマスを持つ行は、詰められる分の比で縮める (= 縮めきっても入らなければ、下で止める)
        cut = bring_down(heights, floors, needs - area.height)
        if cut is not None:
            heights, needs = cut, area.height
    if needs < area.height and page.theme.box_height == "page" and any(grows):
        # 頁の高さを使う資料では、箱を持つ行が残りを等しく受ける (= 字の分の高さに、等しい取り分を足す)
        more = iter(spread(area.height - needs, sum(grows)))
        heights = [height + (next(more) if grown else 0) for height, grown in zip(heights, grows)]
        needs = area.height
    if needs > area.height:
        raise PageFullError(f"{where}: the rows of the grid need {needs} EMU of height for their cells and there are "
                            f"{area.height} — fewer or shorter cells; nothing will shrink")
    rows, top = [], area.top
    for height in heights:
        rows.append(Rect(area.left, top, area.width, height))
        top += height + gap
    return rows


def _last_row(cell: dict, what: str) -> int:
    """The last row a cell of a grid covers, from 1 (= its `at` row and the rows its `span` runs over)."""
    at = read_pair(cell, "at", None, what, "the row and the column of its top left corner, from 1, as in at = [1, 2]")
    span = read_pair(cell, "span", (1, 1), what, "how many rows and how many columns it covers, as in span = [2, 1] "
                 "(= 1 and 1 when left out)")
    return at[0] + span[0] - 1
