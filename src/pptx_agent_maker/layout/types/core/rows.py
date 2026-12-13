"""How rows of cells (or cells on a grid) are laid out, each cell holding one part: the layout of `compose`.

段は上から下、マスは左から右に枠を割り、マスごとに部品の口 (= `core/part.py`) を呼んで測って置く。ここは部品の
名前を知らない。決まりの全体は `bodies/compose.py` の説明が持つ。

**止める文の前置き (= どの段のどのマスか) と、ValueError を PageTypeError に変えるのは、ここの `said_from` 1 か所だけ。**
部品は前置きを付けない。

呼ぶのは頁の型 `compose` (= `stack`・`lay_grid`) と、中に段を持つ部品 (= `cells/rows.py`・`cells/panel.py` が
`stack`・`rows_height`・`bare` を、自分の高さで立つ部品が `standing` を)、字の下に段を持つ箱 (= compose のカードと
流れ図のノードが `Box`・`box_height`・`fitted_box_height`・`place_box` を)。

**段の外で 1 マスの部品を扱う物** (= 表のセルの部品・重ねる部品) は、`cell_part` (読む)・`cell_height` (測る)・
`cell_fit` (幅から決まる高さ)・`place_cell` (矩形に置く) を呼ぶ。どれも止める文の前置きと型の変換をここで付ける。
後から描く部品は、描いた枠を `drawn_frame` で id から引き、自分の描く要素に `tagged` で印を付ける (= 書き出しが図形の名前に書き、検査が読む)。
**位置を付けるのは `place_cell` の 1 か所**: 部品が描いた要素全部に、その部品の名前と、マスの宣言の木の道 (= `core/where.py`。
`rows.0.cells.1.panel.rows.0.cells.0` の形) を付ける。中の部品が先に付けた要素は、中の物のまま残る。

**マスは部品の上に別の部品を重ねられる (= `layers`)。**重ねる部品は、下の部品が描いた枠 (= 描いた枠が無い部品は
マス) の中に、その枠に対する割合で置く (= `at` は `[横, 縦]` で左上が 0、右下が 1。幅は `width`、高さは部品が測る
か、幅から決まるか、`height`)。枠の外へ出る物と、重ねる物どうしの重なりは止める。重ねた部品は入れ子にしない
(= 中に `layers` を持てない)。描いた要素の位置は `layers` を通り、重なりの検査はその組を数えない。

**格子は入れ子にできる (= 格子のマスの部品 `grid`。`cells/grid.py`)。**格子の組み方 (`core/grid.py` の `lay_cells`) は、格子・マス・背景・
枠・場所の名前・寄せ幅を引数で受ける。中の格子は寄せ幅 0 で割る (= 外のマスが既に寄せている)。段の頁は、段を
覆う背景 (`backdrops` の `from`・`to`) を持てる (= `stack` の `backdrops`)。

**残りの高さを配れない箱 (= 流れ図のノード) の中は `fitting` で組む。**渡された高さを使う部品は、幅から決まる高さ
(= 部品の `fit`。絵は幅 ÷ 縦横比) を取り分の比にして残りを分け合う。箱がちょうどその高さなら、どの部品も自分の
高さになり、箱が低く詰められた時は、同じ比で縮む。
"""

from __future__ import annotations

import dataclasses
import math
import re
from contextlib import contextmanager
from dataclasses import dataclass
from numbers import Real
from typing import Iterator

from ...geometry import Rect
from ...parts.page import Card, Page, PageFullError
from .part import PARTS, LaidCell, Part, Room, held
from .frame import used_bottom
from .read import Spec, only_keys, read_tone, read_weight
from .registry import PageTypeError
from .row_keys import (CONTENT, ROW_KEYS, lay_columns, matched, read_snug, row_gap, row_gaps)
from .shrink import bring_down
from .stack import card_height, spread
from .where import drawn_at

#: 部品がマスより低い時に、マスの中で縦に置く位置 (= `valign`。書かなければ上端)
VALIGNS = ("top", "middle", "bottom")
#: 部品のほかにマスが書けるキー (= 矢印の名前と縦の位置と重ねる部品。段のマスは `weight` を、格子のマスは `at`・`span` を
#: 書き足せる)
CELL_OWN_KEYS = ("valign", "id", "layers")
#: 重ねる部品が、部品のほかに書けるキー (= 置く所・幅・高さと矢印の名前)
LAYER_KEYS = ("at", "width", "height", "id")
#: 重ねる部品の幅を書かない時の、下の部品が描いた枠の幅に対する割合
LAYER_WIDTH = 0.3
#: 格子のマスの中身を、覆う範囲の四方から内側へ寄せる幅 (= 使い方の `gap_m` に対する比。隣り合う箱の間は、この幅の
#: 2 つ分と列や行の間になる。背景は覆う範囲いっぱいのまま)
GRID_INSET = 1 / 2
#: 背景が地の色を言わない時の役 (= 薄い地。箱が載る背景なので、意味を持たない地)
BACKDROP_TONE = "band"
#: 段の背景が読むキー (= 覆う最初と最後の段の番号。1 から、両端を含む。線表の帯と同じ言い方)
BAND_KEYS = ("from", "to", "tone")
#: 図形の印に書ける形 (= 小文字の語を `-` でつなぐ。書き出しが図形の名前の `:` で区切って書くので、`:` を含まない)
TAG_FORM = re.compile(r"[a-z]+(-[a-z]+)*")


def cell_keys() -> frozenset[str]:
    """The keys a cell may write: the name of every part, the keys each part reads, and the cell's own."""
    return frozenset({*CELL_OWN_KEYS, *PARTS, *(key for part in PARTS.values() for key in part.keys)})


@dataclass(frozen=True)
class Box:
    """A box with its words, and the rows of cells it holds under them (= [] for none): a compose card, a flow's node."""

    card: Card
    rows: list
    #: 止める文の前置き (= 中の段の場所もここから言う)
    where: str
    #: 自分の高さは中の段を `fit` で数えた高さか (= 流れ図のノード。書かなければ、中の段が残りを取る箱)
    fit: bool = False


def stack(page: Page, spec: Spec, rows, area: Rect, where: str, seen: list[LaidCell], *, fitting: bool = False,
          backdrops: list | None = None) -> None:
    """Lay rows down inside `area`: natural rows at their own height, the rest sharing what is left (= `fitting`: by what they fit).

    `backdrops` は段を覆う背景 (= `[{ from = 2, to = 3, tone = "band" }]`。頁の段だけが書く)。覆う段のマスは、背景の
    四方から `gap_m` の `GRID_INSET` だけ内へ寄せる (= 背景の縁にカードの縁が付かない)。段の上端を全部数えてから、
    背景 → マスの順に描く。

    `snug` の段 (= `core/row_keys.py`) は、描く時に、前の段が置いた全部の要素の一番下から始まる (= 段の上端を数えた
    後の場所から、上へ詰める)。その段と下の段のマスは、詰めたぶんだけ動く。
    """
    gap = page.theme.spacing.gap_y
    bands = _read_bands(spec, backdrops, rows, where)
    by = round(page.theme.spacing.gap_m * GRID_INSET) if bands else 0
    narrow = frozenset(number for first, last, _tone in bands for number in range(first, last + 1))
    laid = _measure(page, spec, rows, area.width, where, fitting=fitting, narrow=narrow, by=by)
    gaps = row_gaps(page, rows, gap, where)
    snug = [read_snug(row, number, "weight" in row, where) for number, row in enumerate(rows, start=1)]
    if bands and any(snug):
        raise PageTypeError(f"{where}: a page with `backdrops` over its rows has no `snug` row — a backdrop is set where "
                            "the rows stand before they are drawn, and a row that moves up would leave it behind")
    laid = _brought_down(page, spec, laid, sum(gaps) + 2 * by * len(bands) - area.height, where)
    fixed = sum(height for _row, _cells, height, _weight, _g in laid if height is not None) + 2 * by * len(bands)
    laid = _by_fit(page, spec, laid, area.height - fixed - sum(gaps), fitting, where)
    shares = sum(weight for _row, _cells, height, weight, _g in laid if height is None)
    left_over = area.height - fixed - sum(gaps)
    if left_over < 0 or (shares and left_over <= 0):
        raise PageFullError(
            f"{where}: the rows need {fixed + sum(gaps)} EMU of height before any "
            f"picture or diagram gets room, and there are {area.height} — fewer or shorter "
            "parts, or two pages; nothing will shrink")
    # 残りを取る段 (= 絵や型) が無ければ、カードを持つ段が残りを等しく受ける (= `weight` を書いた段は取る側)
    growing = sum(1 for _row, _cells, height, _weight, grows in laid if grows and height is not None)
    more = iter(spread(left_over, growing) if growing else [])
    top = area.top
    # 描く前に、全部の段のマスを頁のマスの並びに足す (= 上の段の部品が描く時に、下の段のマスを `drawn_frame` で
    # 引ける。描いた枠は、描くまでマスの矩形)。入れ子の段の中のマスは、その後に描きながら足される
    framed = []
    starts = {first: tone for first, _last, tone in bands}
    ends = {last for _first, last, _tone in bands}
    grounds = []
    for number, (row, cells, height, weight, grows) in enumerate(laid, start=1):
        if height is None:
            tall = int(left_over * weight / shares)
        else:
            tall = height + (next(more) if grows and not shares else 0)
        top += gaps[number - 1]
        if number in starts:
            grounds.append((top, starts[number]))
            top += by
        side = by if number in narrow else 0
        ats = []
        for index, (cell, column, natural) in enumerate(cells, start=1):
            rect = Rect(area.left + side + column.left, top, column.width, tall)
            ats.append(len(seen))
            seen.append(LaidCell(str(cell["id"]) if "id" in cell else None, rect,
                                 blank_cell(spec, cell, f"{where}: row {number}, cell {index}"), rect))
        framed.append((number, cells, height, ats, top))
        if number in ends:
            band_top, tone = grounds.pop()
            page.backdrop(Rect(area.left, band_top, area.width, top + tall + by - band_top), tone)
            top += by
        top += tall
    drawn_from = len(page.elements)
    lifted = 0
    for number, cells, height, ats, slot in framed:
        if snug[number - 1]:
            # 前の段が置いた全部の要素の一番下 (= 名の字も数える) から始め、下の段も同じだけ上げる
            lifted = min(used_bottom(page, area, drawn_from) + gaps[number - 1] - slot, 0)
        if lifted:
            for at in ats:
                moved = Rect(seen[at].rect.left, seen[at].rect.top + lifted, seen[at].rect.width, seen[at].rect.height)
                seen[at] = LaidCell(seen[at].cell_id, moved, seen[at].blank, moved)
        # 入れ物 (= と段を持つカード) と並ぶカードは、字をその見出しと同じ上端から置く (= 見出しどうしが同じ高さに並ぶ)
        by_panel = any(_aligns_beside(spec, cell, f"{where}: row {number}, cell {index}")
                       for index, (cell, _column, _natural) in enumerate(cells, start=1))
        for index, ((cell, _column, natural), at) in enumerate(zip(cells, ats), start=1):
            rect = seen[at].rect
            what = f"{where}: row {number}, cell {index}"
            try:
                drawn = place_cell(page, spec, cell, rect, natural, height is not None, what, seen, by_panel=by_panel,
                                   floor=area.bottom)
            except PageFullError as reason:
                if height is not None or not fixed:
                    raise
                # 中で足りなくなった時、書く人が動かせるのは、この段の外で高さを取っている段の方
                raise PageFullError(
                    f"{reason} (= {where}: row {number} shares the {left_over} EMU the other rows leave of "
                    f"{area.height}, and they take {fixed} — shorter rows beside it give it more)") from reason
            if drawn is not None:
                seen[at] = drawn_entry(seen[at], drawn, cell)
            if "layers" in cell:
                lay_layers(page, spec, cell, seen[at].drawn, what, seen)


def rows_height(page: Page, spec: Spec, rows, width: int, where: str, *, fitting: bool = False) -> int | None:
    """How tall rows are for their own words, the gaps between them counted; None when one of them shares the rest.

    `fitting` では None を返さない (= 残りを分け合う段は、部品が幅から決まる高さで数える)。
    """
    if fitting:
        fixed, fitted = _fitted_heights(page, spec, rows, width, where)
        return fixed + fitted
    laid = _measure(page, spec, rows, width, where)
    if any(height is None for _row, _cells, height, _weight, _g in laid):
        return None
    return sum(height for _r, _c, height, _w, _g in laid) + sum(row_gaps(page, rows, page.theme.spacing.gap_y, where))


def rows_least(page: Page, spec: Spec, rows, width: int, where: str) -> int | None:
    """How low rows of their own height can be brought, each at its floor; None when no cell of them can be brought down.

    `fit` のカードが中の絵を詰めた高さで数える。`stack` は入らない時に、この下限まで縮める。残りを分け合う段を持つ並びは
    言えない (= None)。
    """
    laid = _measure(page, spec, rows, width, where)
    if any(height is None for _r, _c, height, _w, _g in laid):
        return None
    floors, brings = [], False
    for number, entry in enumerate(laid, start=1):
        brings = brings or any(cell_least(page, spec, cell, column.width, f"{where}: row {number}, cell {index}") is not None
                               for index, (cell, column, _natural) in enumerate(entry[1], start=1))
        floors.append(_floor(page, spec, entry, number, where))
    return sum(floors) + sum(row_gaps(page, rows, page.theme.spacing.gap_y, where)) if brings else None


def rows_floor(page: Page, spec: Spec, rows, width: int, where: str) -> int | None:
    """How low rows stand when shared by what they fit, each at its floor; None when no part in them has a floor.

    自分の高さの段はその高さ、残りを分け合う段はそのマスの下限のうち一番高い物 (= 自分の高さを持つマスはその高さ、
    下限を持たないマスは 0)。
    """
    laid = _measure(page, spec, rows, width, where, fitting=True)
    floors, found = [], False
    for number, (_row, cells, height, _weight, _grows) in enumerate(laid, start=1):
        if height is not None:
            floors.append(height)
            continue
        lows = [cell_floor(page, spec, cell, column.width, f"{where}: row {number}, cell {index}")
                for index, (cell, column, _natural) in enumerate(cells, start=1)]
        found = found or any(low is not None for low in lows)
        floors.append(max(natural if natural is not None else low or 0
                          for low, (_cell, _column, natural) in zip(lows, cells)))
    return sum(floors) + sum(row_gaps(page, rows, page.theme.spacing.gap_y, where)) if found else None


def _floor(page: Page, spec: Spec, entry: tuple, number: int, where: str) -> int:
    """The lowest a laid row stands: its tallest cell at its floor (= a cell with no floor at its own height, by `fit` when it has none)."""
    _row, cells, _height, _weight, _grows = entry
    lows = []
    for index, (cell, column, natural) in enumerate(cells, start=1):
        what = f"{where}: row {number}, cell {index}"
        low = cell_least(page, spec, cell, column.width, what)
        if low is None:
            low = natural if natural is not None else cell_fit(page, spec, cell, column.width, what)
        lows.append(low or 0)
    return max(lows)


def _brought_down(page: Page, spec: Spec, laid: list, over: int, where: str) -> list:
    """The rows of their own height brought down by `over` in all, as far as their cells can (= each by its share of what it can give).

    縮めるのは、自分の高さを詰められる部品 (= `fit` のカード、それを持つ入れ子の段) を持つ段だけ。縮めきっても `over` に
    足りなければ、何も変えない (= 呼ぶ側が止める)。縮めた段のその部品は、縮めた高さで立つ。
    """
    own = [number for number, entry in enumerate(laid, start=1) if entry[2] is not None]
    over += sum(laid[number - 1][2] for number in own)
    if over <= 0:
        return laid
    lows = {number: [cell_least(page, spec, cell, column.width, f"{where}: row {number}, cell {index}")
                     for index, (cell, column, _natural) in enumerate(laid[number - 1][1], start=1)] for number in own}
    if not any(low is not None for each in lows.values() for low in each):
        return laid
    floors = [_floor(page, spec, laid[number - 1], number, where) for number in own]
    cut = bring_down([laid[number - 1][2] for number in own], floors, over)
    if cut is None:
        return laid
    brought = list(laid)
    for number, height in zip(own, cut):
        row, cells, _own, weight, grows = laid[number - 1]
        brought[number - 1] = (row, [(cell, column, height if low is not None else natural)
                                     for (cell, column, natural), low in zip(cells, lows[number])], height, weight, grows)
    return brought


def box_height(page: Page, spec: Spec, box: Box, width: int) -> int | None:
    """How tall a box `width` wide stands: its words, and the rows it holds under them; None when a row shares the rest.

    数え方は入れ物と同じ (= 見出しと字の分、間に `gap_s`、中の段の高さ、上下の `pad`)。中の段は箱の内側の幅で割る。
    """
    if not box.rows:
        return card_height(page, [box.card], width, 1)
    held = rows_height(page, spec, box.rows, max(width - 2 * page.theme.spacing.pad, 1), box.where)
    return None if held is None else _with_words(page, box, width, held)


def fitted_box_height(page: Page, spec: Spec, box: Box, width: int, *, least: bool = False) -> int:
    """How tall a box that is as tall as what it holds stands (= its rows counted by what they fit).

    `least` は、詰められても取る高さ (= 幅から決まる高さの段に 0 を配った時)。
    """
    if not box.rows:
        return card_height(page, [box.card], width, 1)
    fixed, fitted = _fitted_heights(page, spec, box.rows, max(width - 2 * page.theme.spacing.pad, 1), box.where)
    return _with_words(page, box, width, fixed + (0 if least else fitted))


def place_box(page: Page, spec: Spec, box: Box, rect: Rect, seen: list[LaidCell], *, fitting: bool = False) -> None:
    """Draw a box in `rect`, its words from the top (= in every look), and the rows it holds laid out under them.

    ⚠ **濃い地の箱の中へ、字を直に置かない** (= 入れ物と同じ検査。`bare`)。
    """
    s = page.theme.spacing
    if not page.reads_ink(box.card.style):
        found = bare(spec, box.rows, box.where)
        if found:
            raise PageTypeError(
                f"{box.where}: a {found} stands straight on the ground of this box, which is deep in this look "
                f"(= tone {box.card.style.tone!r}), and the ink of the body does not read on it — put it in a card, "
                "give the box a pale tone, or set the deck's `card_look` to \"outlined\"")
    words = card_height(page, [box.card], rect.width, 1) - 2 * s.pad
    page.boxes(rect, [box.card], top=True, words=words)
    inner = rect.inset(s.pad)
    under = words + s.gap_s if words else 0
    stack(page, spec, box.rows, Rect(inner.left, inner.top + under, inner.width, inner.height - under), box.where, seen,
          fitting=fitting)


def bare(spec: Spec, rows, where: str) -> str:
    """The first part under these rows that would stand straight on the ground of the box above it (= '' for none).

    部品そのものを先に見る: 何かを描き (= 中の段を持たないか、中の段を自分の箱に持つ部品)、自分の地を持たない部品は
    止める。中は箱ごとの地で見る: 自分の箱の地の上に段を持つ部品 (= `grounds_inside`。カード・入れ物) の中は、
    その箱の地で描く時に見るので、ここでは見ない。自分では何も描かない部品 (= 入れ子の段) の中は、同じ地の上として
    下まで見る。
    """
    for number, row in enumerate(rows, start=1):
        for index, cell in enumerate(row["cells"], start=1):
            what = f"{where}: row {number}, cell {index}"
            part = held(cell)
            read = part.read(spec, cell, what)
            boxes = part.inner_rows(cell)
            draws = part.traits.grounds_inside or not boxes
            if draws and not part.own_ground(read):
                return part.traits.called_bare or part.name
            if part.traits.grounds_inside:
                continue
            for inner in boxes:
                found = bare(spec, inner, what)
                if found:
                    return found
    return ""


def cell_part(cell: dict, what: str) -> Part:
    """The one part a cell holds, refused when it writes a key another part reads or a `valign` it cannot take.

    止める文は `what` (= どのマスか) から言う。段の外で部品を 1 つ置く物 (= 表のセル・重ねる物) も、ここで読む。
    """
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


def cell_height(page: Page, spec: Spec, cell: dict, width: int, what: str) -> int | None:
    """How tall a cell is for its own words at `width`, or None when it takes whatever room it is given."""
    part = cell_part(cell, what)
    with said_from(what, typed=False):
        return part.measure(page, spec, part.read(spec, cell, what), width, what)


def cell_least(page: Page, spec: Spec, cell: dict, width: int, what: str) -> int | None:
    """The lowest a cell can be brought when its row does not fit; None for a part that is not brought down."""
    part = cell_part(cell, what)
    with said_from(what, typed=False):
        return part.least(page, spec, part.read(spec, cell, what), width, what)


def cell_fit(page: Page, spec: Spec, cell: dict, width: int, what: str) -> int | None:
    """The height a cell whose part takes the room it is given asks for at `width`; None when its width tells none.

    部品の `fit` (= 絵は幅 ÷ 縦横比)。`cell_height` が None を返す部品の、幅から決まる高さを引く口。
    """
    part = cell_part(cell, what)
    with said_from(what, typed=False):
        return part.fit(page, spec, part.read(spec, cell, what), width, what)


def cell_floor(page: Page, spec: Spec, cell: dict, width: int, what: str) -> int | None:
    """The lowest a cell that takes the room it is given stands at `width`; None for a part that shrinks without a floor."""
    part = cell_part(cell, what)
    with said_from(what, typed=False):
        return part.floor(page, spec, part.read(spec, cell, what), width, what)


def place_cell(page: Page, spec: Spec, cell: dict, rect: Rect, natural: int | None, own_row: bool,
               what: str, seen: list[LaidCell], *, by_panel: bool = False, floor: int | None = None) -> Rect | None:
    """Put one cell's part in its rect; the box it is drawn in, where an arrow ends (= None when that is the cell itself).

    `natural` は `cell_height` が返した高さ。`own_row` は、段が中身の言葉ぶんの高さの段か (= その段のカードは段の
    高さに揃える)。`by_panel` は、同じ段に入れ物が在るか (= カードの字を、入れ物の見出しと同じ上端から置く)。
    残りを分け合う段では、自分の高さを持つ部品は自分の高さのまま上に寄る (= 頁の高さを配らない)。
    頁の高さを使う資料 (= `box_height = "page"`) では、カードと入れ物はどの段でも置かれたマスを使い切る。

    ⚠ **分け合う段が、自分の高さを持つ部品 (= `stops_short`) より低ければ止まる。**段の高さに切り詰めて置いていた
    間は、カードの字が箱からはみ出し、文章の枠は字より短かった。入れ子の段と表は、自分で同じことを言う。

    `floor` は、マスを含む段の並びの枠の下端 (= 書かなければマスの下端)。下に続く物の読み方が、置いた所からここまでを使う。

    返す矩形は、矢印 (`links`) が付く箱 (= マスより低く描いた部品は、描いた箱。マスの余りに矢印を付けない)。
    """
    part = cell_part(cell, what)
    if natural is not None and natural > rect.height and part.traits.stops_short:
        hint = part.overflow_hint(page, spec, part.read(spec, cell, what), rect.width, what)
        raise PageFullError(
            f"{what}: this {part.name} needs {natural} EMU of height and its row has {rect.height} — "
            "give the row a larger `weight`, or take something off the page; nothing will shrink"
            + (f" ({hint})" if hint else ""))
    fitted = rect if natural is None else standing(rect, min(natural, rect.height), cell.get("valign", "top"))
    with said_from(what, typed=True), drawn_at(spec, cell) as where, tagged(page, part=part.name, where=where):
        return part.draw(page, spec, part.read(spec, cell, what), rect, what,
                         Room(own_row, by_panel, seen, fitted, rect.bottom if floor is None else floor))


def drawn_frame(seen: list[LaidCell], cell_id: str) -> Rect | None:
    """The frame the part of the cell named `cell_id` drew, among the cells laid so far; None when none is named so.

    後から描く部品 (= 表の列に揃えるグラフ) が、前に置いたマスの描いた枠を引く口。同じ id のマスが 2 つあれば、
    頁の組み方が後で止める (= ここは先の方を返す)。
    """
    return next((laid.drawn for laid in seen if laid.cell_id == cell_id), None)


@contextmanager
def tagged(page: Page, tag: str = "", *, part: str = "", where: str = "") -> Iterator[None]:
    """Mark every element drawn on the page inside the block with `tag` (= `"cell-part"`), the `part` that drew it, and `where` it stands.

    書き出しが図形の名前に `pam:<印か部品の名前>:<位置>:<番号>` と書き、検査が pptx の上でどの図形が何かを読む。
    中の塊で印・部品の名前・位置を付けた要素は、その値のまま残す (= 表のセルに重ねた部品は `cell-part`、その位置は
    一番内側の部品の物。一番内側が、その図形が何かを言う)。
    """
    if tag and not TAG_FORM.fullmatch(tag):
        raise ValueError(f"a tag is lower-case words joined by '-', as in \"cell-part\", not {tag!r}")
    first = len(page.elements)
    yield
    page.elements[first:] = [dataclasses.replace(element, tag=element.tag or tag, part=element.part or part,
                                                 where=element.where or where)
                             for element in page.elements[first:]]


def standing(rect: Rect, height: int, valign: str) -> Rect:
    """Where in its cell `rect` a part `height` tall stands: at the top, in the middle or at the bottom (= `valign`)."""
    spare = rect.height - height                  # 部品がマスより低い時の余り (= マスの高さを使い切る時は 0)
    return Rect(rect.left, rect.top + {"top": 0, "middle": spare // 2, "bottom": spare}[valign], rect.width, height)


def drawn_entry(seen: LaidCell, drawn: Rect, cell: dict) -> LaidCell:
    """A cell's entry once its part is drawn in `drawn`, a rect lower than the cell: where an arrow ends is the box drawn.

    矢印の端は、どの部品も描いた箱。矢印が通れない所 (= 障害) は、`obstacle_is_drawn` の部品 (= 入れ物) だけ描いた
    箱で、ほかの部品はマスのまま (= 中身のあるマスは、描いた所の外も塞ぐ。入れ物の余りは前から空きとして横切れる)。
    """
    return LaidCell(seen.cell_id, drawn if held(cell).traits.obstacle_is_drawn else seen.rect, seen.blank, drawn)


def lay_layers(page: Page, spec: Spec, cell: dict, frame: Rect, what: str, seen: list[LaidCell]) -> None:
    """Lay the parts a cell writes in `layers` over `frame`, the box its own part drew, each tagged `layer`.

    重ねる部品は書いた順に置き、`id` を書いた物は頁のマスの並びに足す (= 矢印が付く)。

    ⚠ **下の部品が描いた枠の外へ出さない。重ねる物どうしを重ねない。**出れば、どれがどれだけ出るかを言って止める
    (= 縮めない)。重ねる物どうしの重なりは、どちらが上かを書く人が決められないので止める。
    """
    placed: list[tuple[str, Rect]] = []
    for number, layer in enumerate(listed_items(cell["layers"], "layers", what), start=1):
        where = f"{what}, layer {number}"
        part, rect, natural = _layer(page, spec, layer, frame, where)
        for other, taken in placed:
            if rect.overlaps(taken):
                raise PageTypeError(f"{where} lies over {other} — the parts laid over one part stand side by side, "
                                    "not on each other; move `at`, or make them narrower or lower")
        placed.append((f"layer {number}", rect))
        at = len(seen)
        seen.append(LaidCell(str(layer["id"]) if "id" in layer else None, rect, blank_cell(spec, layer, where), rect))
        drawn = place_cell(page, spec, layer, rect, natural, True, where, seen)
        if drawn is not None:
            seen[at] = drawn_entry(seen[at], drawn, layer)


def _layer(page: Page, spec: Spec, layer, frame: Rect, where: str) -> tuple[Part, Rect, int | None]:
    """The part one layer holds, the rect it stands in over `frame`, and the height it measured (= None when it has none).

    高さは、部品が字の分を測る (`measure`) → 幅から決まる (`fit`) → 書いた `height` (= 枠の高さに対する割合) の順。
    前の 2 つが値を返す部品に `height` を書けば止め、どれも無ければ `height` を求める。
    """
    if not isinstance(layer, dict):
        raise PageTypeError(f"{where}: a layer is a table, as in {{ at = [0.6, 0.1], card = {{ heading = \"…\" }} }}")
    if _holds_layers(layer):
        raise PageTypeError(f"{where}: a part laid over another holds no `layers` of its own, however deep — lay them "
                            "over the part under it instead")
    only_keys(layer, {*LAYER_KEYS, *PARTS, *(key for part in PARTS.values() for key in part.keys)}, where)
    _off_the_grid(layer, where)
    part = cell_part(layer, where)
    if part.name == "legend":
        raise PageTypeError(f"{where}: the legend stands in a cell of its own (= `legend = true`), not over a part")
    across, down = _layer_at(layer, where)
    width = round(frame.width * _layer_share(layer, "width", LAYER_WIDTH, where))
    natural = cell_height(page, spec, layer, width, where)
    told = natural if natural is not None else cell_fit(page, spec, layer, width, where)
    if "height" in layer and told is not None:
        raise PageTypeError(f"{where}: this {part.name} is {told} EMU tall at the width it is given (= its words or "
                            "its width tell its height) — leave `height` out")
    if told is None and "height" not in layer:
        raise PageTypeError(f"{where} has no `height` — a {part.name} takes the height it is given; write its share "
                            "of the height of the part under it, as in height = 0.4")
    height = told if told is not None else round(frame.height * _layer_share(layer, "height", None, where))
    rect = Rect(frame.left + round(frame.width * across), frame.top + round(frame.height * down), width, height)
    if not frame.contains(rect):
        out = [f"{past} EMU past the {edge}" for past, edge in ((rect.right - frame.right, "right edge"),
                                                                 (rect.bottom - frame.bottom, "bottom")) if past > 0]
        raise PageFullError(f"{where}: this {part.name} runs {' and '.join(out)} of the part under it "
                            f"({frame.width} x {frame.height} EMU) — move `at` up or left, or make it narrower; "
                            "nothing will shrink")
    return part, rect, natural


def _layer_at(layer: dict, where: str) -> tuple[float, float]:
    """Where a layer's top left corner stands on the part under it: `at = [across, down]`, each from 0 to 1."""
    means = ("where its top left corner stands on the part under it, [across, down] from 0 to 1, like a figure's "
             "marks — not a grid cell's [row, column]: as in at = [0.6, 0.1]")
    if "at" not in layer:
        raise PageTypeError(f"{where} has no `at` — it is {means}")
    written = layer["at"]
    if (not isinstance(written, list) or len(written) != 2
            or any(isinstance(number, bool) or not isinstance(number, Real) or not math.isfinite(number)
                   or not 0 <= number <= 1 for number in written)):
        raise PageTypeError(f"{where}: `at` is {means}, not {written!r}")
    return float(written[0]), float(written[1])


def _layer_share(layer: dict, key: str, unsaid: float | None, where: str) -> float:
    """A share of the frame of the part under a layer (= `width`, `height`): a number above 0, up to 1."""
    value = layer.get(key, unsaid)
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value) or not 0 < value <= 1:
        raise PageTypeError(f"{where}: `{key}` is a share of the {key} of the part under it, above 0 and up to 1, "
                            f"as in {key} = 0.3, not {value!r}")
    return float(value)


def _holds_layers(cell: dict) -> bool:
    """Whether a cell writes `layers`, on itself or on any cell in the rows inside its part, however deep."""
    if "layers" in cell:
        return True
    return any(_holds_layers(inner) for part in PARTS.values() if part.name in cell
               for rows in part.inner_rows(cell) for row in rows if isinstance(row, dict)
               for inner in (row.get("cells") if isinstance(row.get("cells"), list) else []) if isinstance(inner, dict))


def _read_bands(spec: Spec, backdrops, rows, where: str) -> list[tuple[int, int, str]]:
    """The rows each backdrop of a page of rows covers, from 1 and both ends in, and its tone: `{ from = 2, to = 3 }`."""
    bands: list[tuple[int, int, str]] = []
    count = len(rows) if isinstance(rows, list) else 0
    covered: dict[int, str] = {}
    for number, backdrop in enumerate(listed_items(backdrops, "backdrops", where), start=1):
        what = f"{where}: backdrop {number}"
        only_keys(backdrop, set(BAND_KEYS), what, " `at` and `span` cover the squares of a page written as a `grid`, not its rows")
        ends = [backdrop.get(key) for key in ("from", "to")]
        if any(isinstance(end, bool) or not isinstance(end, int) for end in ends) or not 1 <= ends[0] <= ends[1] <= count:
            raise PageTypeError(f"{what}: `from` and `to` are the first and the last row it covers, from 1 and both "
                                f"in, as in from = 2, to = 3 (= the page has {count} rows), not {ends[0]!r} and {ends[1]!r}")
        for row in range(ends[0], ends[1] + 1):
            if row in covered:
                raise PageTypeError(f"{what} and {covered[row]} both cover row {row} — a row is covered by one backdrop")
            covered[row] = f"backdrop {number}"
        bands.append((ends[0], ends[1], read_tone(spec, backdrop, what, BACKDROP_TONE)))
    return sorted(bands)


def _off_the_grid(cell: dict, what: str) -> None:
    """Refuse a grid laid over a part (= `layers`): a grid stands in a cell of a grid or of rows, not on another part (see `cells/grid.py`)."""
    if "grid" in cell:
        raise PageTypeError(f"{what}: a `grid` is laid over a part — a grid stands in a cell of a grid or of a row, "
                            "so set it beside the part, or stack them with `rows`")


def listed_items(written, key: str, where: str) -> list:
    """A list of tables a page writes (= `cells`, `backdrops`); nothing when it does not write it."""
    if written is None:
        return []
    if not isinstance(written, list):
        raise PageTypeError(f"{where}: `{key}` is a list of tables, written [[{key}]]")
    return written


def _aligns_beside(spec: Spec, cell: dict, what: str) -> bool:
    """Whether the cards beside a cell set their words from the top (= its part says so, by what it holds)."""
    part = held(cell)
    return part.aligns_beside(part.read(spec, cell, what))


def blank_cell(spec: Spec, cell: dict, what: str) -> bool:
    """Whether a cell holds nothing (= `text = ""`): space a link may cross, and words may stand over."""
    part = held(cell)
    return part.blank(part.read(spec, cell, what))


def grows_with_page(page: Page, cell: dict) -> bool:
    """Whether a cell holds boxes that take the height their row has (= a part that fills its cell, or rows with one inside).

    頁の高さを使う資料 (= `box_height = "page"`) でだけ、カードと入れ物は字の分の高さで止まらない。自分の高さで立つ
    部品 (= `keeps_height`。木) の中は歩かない: 中にカードが在っても、部品は段の高さを使わないので、伸びた分が空く。
    """
    if page.theme.box_height != "page":
        return False
    part = held(cell)
    return part.traits.fills_cell or (not part.traits.keeps_height and any(
        grows_with_page(page, inner) for rows in part.inner_rows(cell) for row in rows for inner in row["cells"]))


def _with_words(page: Page, box: Box, width: int, held: int) -> int:
    """The height of a box whose rows are `held` tall: its words over them, `gap_s` between, `pad` round both."""
    words = card_height(page, [box.card], width, 1)
    return words + (page.theme.spacing.gap_s if words > 2 * page.theme.spacing.pad else 0) + held


def _fitted_heights(page: Page, spec: Spec, rows, width: int, where: str) -> tuple[int, int]:
    """Rows laid by what they fit: the height of the rows of their own height and the gaps, and that of the rest."""
    laid = _measure(page, spec, rows, width, where, fitting=True)
    fixed = sum(height for _r, _c, height, _w, _g in laid if height is not None)
    fitted = sum(weight for _r, _c, height, weight, _g in laid if height is None)
    return fixed + sum(row_gaps(page, rows, page.theme.spacing.gap_y, where)), fitted


def _measure(page: Page, spec: Spec, rows, width: int, where: str, *, fitting: bool = False,
             narrow: frozenset[int] = frozenset(), by: int = 0):
    """Each row with its cells, the row's own height (None = it shares the rest), its share, and whether it grows.

    `fitting` では、残りを分け合う段の取り分は、その段で一番高いマスの高さ (= 渡された高さを使う部品は `fit`)。
    `narrow` の段 (= 背景が覆う段の番号) は、左右から `by` ずつ寄せた幅で割る。
    """
    if not isinstance(rows, list) or not rows:
        raise PageTypeError(f"{where}: `rows` is empty — write at least one [[…rows]] with its cells")
    gap = page.theme.spacing.gap_x
    laid = []
    for number, row in enumerate(rows, start=1):
        what = f"{where}: row {number}"
        only_keys(row, set(ROW_KEYS), what)
        cells = row.get("cells")
        if not isinstance(cells, list) or not cells:
            raise PageTypeError(f"{what} has no cells — write [[…cells]] under it, one per part")
        for index, cell in enumerate(cells, start=1):
            only_keys(cell, {"weight", *cell_keys()}, f"{what}, cell {index}")
        taken = _content_widths(page, spec, cells, what)
        weights = [read_weight(cell, f"{what}, cell {index}") if width_taken is None else 1.0
                   for index, (cell, width_taken) in enumerate(zip(cells, taken), start=1)]
        columns = lay_columns(max(width - 2 * by, 1) if number in narrow else width, row_gap(page, row, gap, what),
                              weights, taken, what)
        measured = [(cell, column, cell_height(page, spec, cell, column.width, f"{what}, cell {index}"))
                    for index, (cell, column) in enumerate(zip(cells, columns), start=1)]
        shares = "weight" in row
        naturals = [natural for _cell, _column, natural in measured]
        height = None if shares or None in naturals else max(naturals)
        weight = read_weight(row, what)
        if fitting and height is None:
            weight = _fitted_share(page, spec, row, measured, what)
        laid.append((row, measured, height, weight, any(grows_with_page(page, cell) for cell in cells)))
    heights = matched(rows, [height for _row, _cells, height, _weight, _g in laid], where)
    return [(row, cells, height, weight, grows)
            for (row, cells, _own, weight, grows), height in zip(laid, heights)]


def _content_widths(page: Page, spec: Spec, cells: list, what: str) -> list[int | None]:
    """The width each cell of a row takes for its own words (= its `weight = "content"`), None for a cell that shares by `weight`."""
    taken: list[int | None] = []
    for index, cell in enumerate(cells, start=1):
        if cell.get("weight") != CONTENT:
            taken.append(None)
            continue
        where = f"{what}, cell {index}"
        part = cell_part(cell, where)
        with said_from(where, typed=False):
            wide = part.natural_width(page, spec, part.read(spec, cell, where), where)
        if wide is None:
            raise PageTypeError(f"{where}: `weight = \"{CONTENT}\"` takes the width of the words a text holds, and this cell "
                                f"holds a {part.name} — give it a number, as in weight = 2")
        taken.append(wide)
    return taken


def _by_fit(page: Page, spec: Spec, laid: list, left_over: int, fitting: bool, where: str) -> list:
    """The rows that share the rest, shared by what they fit when what they fit does not all go in what is left.

    書かなければ、残りを取る段は等しく分け合う (= 絵は自分の幅から決まる高さで立つので、入るなら何も変わらない)。
    幅から決まる高さの合計が残りを超える時だけ、比をその高さにする (= 絵の段どうしが同じ比で縮む)。`weight` を書いた
    段や、幅から高さが決まらない部品を含む段が 1 つでもあれば、書いた比のまま。字の段は縮めない (= 残りを取らない)。

    ⚠ **段は下限 (= 絵は `Part.floor` の `figure_floor` と名の分、字や札は自分の高さ) より低く配らない。**比で配ると
    下限を割る段は、下限の高さで固め、残りの高さを残りの段で比に配り直す (= また割る段が出れば固めて繰り返す。
    flexbox が `min-height` を守る時の配り方)。横長の絵は幅から決まる高さが低いので、縦長の絵と積むと、比だけで配られた
    横長の絵が `figure_floor` を割って頁が止まっていた (= 縦長の絵と横長の絵を縦に積んだマス)。全部の段の下限の合計が
    残りを超える時は、書いた比のまま (= 止めるのは描く時)。
    """
    sharing = [(number, entry) for number, entry in enumerate(laid, start=1) if entry[2] is None]
    if fitting or not sharing or left_over <= 0 or any("weight" in entry[0] for _number, entry in sharing):
        return laid
    wanted: dict[int, int] = {}
    floors: dict[int, int] = {}
    for number, (_row, cells, _height, _weight, _grows) in sharing:
        try:
            heights = [natural if natural is not None else cell_fit(page, spec, cell, column.width,
                                                                    f"{where}: row {number}, cell {index}")
                       for index, (cell, column, natural) in enumerate(cells, start=1)]
            lows = [natural if natural is not None
                    else cell_floor(page, spec, cell, column.width, f"{where}: row {number}, cell {index}")
                    for index, (cell, column, natural) in enumerate(cells, start=1)]
        except (PageTypeError, PageFullError):
            return laid                              # 幅から高さを数えられない中身は、書いた比のまま (= 止めるのは描く時)
        if None in heights:
            return laid
        wanted[number] = max(max(heights), 1)
        floors[number] = min(max(low or 0 for low in lows), wanted[number])
    if sum(wanted.values()) <= left_over:
        return laid
    shares = _shares_above_floors(wanted, floors, left_over)
    return [(row, cells, height, float(shares.get(number, weight)), grows)
            for number, (row, cells, height, weight, grows) in enumerate(laid, start=1)]


def _shares_above_floors(wanted: dict[int, int], floors: dict[int, int], left_over: int) -> dict[int, int]:
    """`left_over` shared by what each row fits, a row that would stand below its floor held at the floor.

    下限を割る段を下限で固め、残りを残りの段が比で分け直す。分け直すとまた割る段が出れば、それも固める。割る段が無ければ、
    比のまま (= `wanted`)。全部の下限の合計が `left_over` を超えれば、どの分け方でも割るので比のまま。固めた時の高さは
    整数で、合計が `left_over` にちょうどなる (= 割り算の丸めで、下限の段が 1 EMU 低く立たない。比を下限に 1 EMU
    足して比べるのも同じ理由)。
    """
    if sum(floors.values()) > left_over:
        return wanted
    held: set[int] = set()
    while True:
        rest = left_over - sum(floors[number] for number in held)
        free = [number for number in wanted if number not in held]
        total = sum(wanted[number] for number in free)
        below = {number for number in free if rest * wanted[number] < (floors[number] + 1) * total}
        if not below:
            break
        held |= below
    if not held:
        return wanted
    heights = {number: floors[number] for number in held}
    for number in free:
        heights[number] = rest * wanted[number] // total
    if free:
        heights[free[-1]] += rest - sum(heights[number] for number in free)
    return heights


def _fitted_share(page: Page, spec: Spec, row: dict, measured: list, what: str) -> int:
    """The height a row of a box that is as tall as what it holds asks for (= its tallest cell, by `fit` where it has none).

    ⚠ **幅から高さが決まらない部品は止める** (= グラフ・輪・重なり・型。どれだけの高さを取るかが決まらない)。
    """
    if "weight" in row:
        raise PageTypeError(f"{what}: a row in a box that is as tall as what it holds takes its height from its cells "
                            "— leave `weight` out")
    heights = []
    for index, (cell, column, natural) in enumerate(measured, start=1):
        if natural is None:
            where = f"{what}, cell {index}"
            natural = cell_fit(page, spec, cell, column.width, where)
            if natural is None:
                raise PageTypeError(
                    f"{where}: the height of this {cell_part(cell, where).name} cannot be told from its width, and a box "
                    "that is as tall as what it holds (= a node of a flow, a box of a ring or a tree) has no rest to "
                    "give it — put it in a `card` of a compose cell, or in a `panel`")
        heights.append(natural)
    return max(heights)


@contextmanager
def said_from(what: str, *, typed: bool) -> Iterator[None]:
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
