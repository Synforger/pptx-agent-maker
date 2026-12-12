"""How rows of cells (or cells on a grid) are laid out, each cell holding one part: the layout of `compose`.

段は上から下、マスは左から右に枠を割り、マスごとに部品の口 (= `core/part.py`) を呼んで測って置く。ここは部品の
名前を知らない。決まりの全体は `bodies/compose.py` の説明が持つ。

**止める文の前置き (= どの段のどのマスか) と、ValueError を PageTypeError に変えるのは、ここの `_said` 1 か所だけ。**
部品は前置きを付けない。

呼ぶのは頁の型 `compose` (= `stack`・`lay_grid`) と、中に段を持つ部品 (= `cells/rows.py`・`cells/panel.py` が
`stack`・`rows_height`・`bare` を、自分の高さで立つ部品が `standing` を)、字の下に段を持つ箱 (= compose のカードと
流れ図のノードが `Box`・`box_height`・`fitted_box_height`・`place_box` を)。

**段の外で 1 マスの部品を扱う物** (= 表のセルの部品・重ねる部品) は、`cell_part` (読む)・`cell_height` (測る)・
`cell_fit` (幅から決まる高さ)・`place_cell` (矩形に置く) を呼ぶ。どれも止める文の前置きと型の変換をここで付ける。
後から描く部品は、描いた枠を `drawn_frame` で id から引き、自分の描く要素に `tagged` で印を付ける (= 書き出しが図形の名前に書き、検査が読む)。

**マスは部品の上に別の部品を重ねられる (= `layers`)。**重ねる部品は、下の部品が描いた枠 (= 描いた枠が無い部品は
マス) の中に、その枠に対する割合で置く (= `at` は `[横, 縦]` で左上が 0、右下が 1。幅は `width`、高さは部品が測る
か、幅から決まるか、`height`)。枠の外へ出る物と、重ねる物どうしの重なりは止める。重ねた部品は入れ子にしない
(= 中に `layers` を持てない)。描いた要素には印 `layer` が付き、重なりの検査はその組を数えない。

**格子は入れ子にできる (= 格子のマスの部品 `grid`。`cells/grid.py`)。**格子の組み方 (`lay_cells`) は、格子・マス・背景・
枠・場所の名前・寄せ幅を引数で受ける。中の格子は寄せ幅 0 で割る (= 外のマスが既に寄せている)。段の頁は、段を
覆う背景 (`backdrops` の `from`・`to`) を持てる (= `stack` の `backdrops`)。

**残りの高さを配れない箱 (= 流れ図のノード) の中は `fitting` で組む。**渡された高さを使う部品は、幅から決まる高さ
(= 部品の `fit`。絵は幅 ÷ 縦横比) を取り分の比にして残りを分け合う。箱がちょうどその高さなら、どの部品も自分の
高さになり、箱が低く詰められた時は、同じ比で縮む。
"""

from __future__ import annotations

import copy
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
from .grid_squares import (cell_inset, frame_of, mark_cover, read_pair, span_of, squares_of, widths_near)
from .read import Spec, only_keys, read_tone, read_weight
from .registry import PageTypeError
from .row_keys import (CONTENT, ROW_KEYS, lay_columns, matched, read_gap, read_snug, row_gap, row_gaps)
from .shrink import bring_down
from .stack import card_height, spread

#: 部品がマスより低い時に、マスの中で縦に置く位置 (= `valign`。書かなければ上端)
VALIGNS = ("top", "middle", "bottom")
#: 部品のほかにマスが書けるキー (= 矢印の名前と縦の位置と重ねる部品。段のマスは `weight` を、格子のマスは `at`・`span` を
#: 書き足せる)
CELL_OWN_KEYS = ("valign", "id", "layers")
#: 重ねる部品が、部品のほかに書けるキー (= 置く所・幅・高さと矢印の名前)
LAYER_KEYS = ("at", "width", "height", "id")
#: 重ねる部品の幅を書かない時の、下の部品が描いた枠の幅に対する割合
LAYER_WIDTH = 0.3
#: 重ねた部品の要素に付ける印 (= 重なりの検査が、下の部品との重なりを数えない)
LAYER_TAG = "layer"
#: 格子の頁の `grid` が読むキー (= 列と行の幅と高さの比。`rows` は比の並びのほかに `"content"` を書ける)
GRID_KEYS = ("columns", "rows", "gap")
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
#: 格子の背景が読むキー (= 覆う範囲と、地の色の役)
BACKDROP_KEYS = ("at", "span", "tone")
#: 段の背景が読むキー (= 覆う最初と最後の段の番号。1 から、両端を含む。線表の帯と同じ言い方)
BAND_KEYS = ("from", "to", "tone")
#: 背景が地の色を言わない時の役 (= 薄い地。箱が載る背景なので、意味を持たない地)
BACKDROP_TONE = "band"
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
                                 _blank(spec, cell, f"{where}: row {number}, cell {index}"), rect))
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
                seen[at] = _drawn(seen[at], drawn, cell)
            if "layers" in cell:
                _lay_layers(page, spec, cell, seen[at].drawn, what, seen)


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
    with _said(what, typed=False):
        return part.measure(page, spec, part.read(spec, cell, what), width, what)


def cell_least(page: Page, spec: Spec, cell: dict, width: int, what: str) -> int | None:
    """The lowest a cell can be brought when its row does not fit; None for a part that is not brought down."""
    part = cell_part(cell, what)
    with _said(what, typed=False):
        return part.least(page, spec, part.read(spec, cell, what), width, what)


def cell_fit(page: Page, spec: Spec, cell: dict, width: int, what: str) -> int | None:
    """The height a cell whose part takes the room it is given asks for at `width`; None when its width tells none.

    部品の `fit` (= 絵は幅 ÷ 縦横比)。`cell_height` が None を返す部品の、幅から決まる高さを引く口。
    """
    part = cell_part(cell, what)
    with _said(what, typed=False):
        return part.fit(page, spec, part.read(spec, cell, what), width, what)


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
        raise PageFullError(
            f"{what}: this {part.name} needs {natural} EMU of height and its row has {rect.height} — "
            "give the row a larger `weight`, or take something off the page; nothing will shrink")
    fitted = rect if natural is None else standing(rect, min(natural, rect.height), cell.get("valign", "top"))
    with _said(what, typed=True):
        return part.draw(page, spec, part.read(spec, cell, what), rect, what,
                         Room(own_row, by_panel, seen, fitted, rect.bottom if floor is None else floor))


def drawn_frame(seen: list[LaidCell], cell_id: str) -> Rect | None:
    """The frame the part of the cell named `cell_id` drew, among the cells laid so far; None when none is named so.

    後から描く部品 (= 表の列に揃えるグラフ) が、前に置いたマスの描いた枠を引く口。同じ id のマスが 2 つあれば、
    頁の組み方が後で止める (= ここは先の方を返す)。
    """
    return next((laid.drawn for laid in seen if laid.cell_id == cell_id), None)


@contextmanager
def tagged(page: Page, tag: str) -> Iterator[None]:
    """Mark every element drawn on the page inside the block with `tag` (= `"layer"`, `"cell-part"`).

    書き出しが図形の名前に `pam:<印>:<頁の中の番号>` と書き、検査が pptx の上でどの図形が何かを読む。印の無い
    頁は今まで通りに書き出される。中の塊で印を付けた要素は、その印のまま残す (= 重ねた表のセルの部品は
    `cell-part`。一番内側の印がその図形が何かを言う)。
    """
    if not TAG_FORM.fullmatch(tag):
        raise ValueError(f"a tag is lower-case words joined by '-', as in \"cell-part\", not {tag!r}")
    first = len(page.elements)
    yield
    page.elements[first:] = [element if element.tag else dataclasses.replace(element, tag=tag)
                             for element in page.elements[first:]]


def standing(rect: Rect, height: int, valign: str) -> Rect:
    """Where in its cell `rect` a part `height` tall stands: at the top, in the middle or at the bottom (= `valign`)."""
    spare = rect.height - height                  # 部品がマスより低い時の余り (= マスの高さを使い切る時は 0)
    return Rect(rect.left, rect.top + {"top": 0, "middle": spare // 2, "bottom": spare}[valign], rect.width, height)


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
    backdrops = _listed(backdrops, "backdrops", where)
    cells = _listed(cells, "cells", where)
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


def _drawn(seen: LaidCell, drawn: Rect, cell: dict) -> LaidCell:
    """A cell's entry once its part is drawn in `drawn`, a rect lower than the cell: where an arrow ends is the box drawn.

    矢印の端は、どの部品も描いた箱。矢印が通れない所 (= 障害) は、`obstacle_is_drawn` の部品 (= 入れ物) だけ描いた
    箱で、ほかの部品はマスのまま (= 中身のあるマスは、描いた所の外も塞ぐ。入れ物の余りは前から空きとして横切れる)。
    """
    return LaidCell(seen.cell_id, drawn if held(cell).traits.obstacle_is_drawn else seen.rect, seen.blank, drawn)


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
        seen.append(LaidCell(str(cell["id"]) if "id" in cell else None, rect, _blank(spec, cell, what), rect))
        # 格子のカードは字を箱の上端から置く (= 行をまたぐカードと 1 行のカードで箱の高さが違い、縦の中央に
        # 置くと、同じ行から始まるカードの見出しの上端がずれる)
        drawn = place_cell(page, spec, cell, rect, natural, True, what, seen, by_panel=True)
        if drawn is not None:
            seen[at] = _drawn(seen[at], drawn, cell)
        if "layers" in cell:
            _lay_layers(page, spec, cell, seen[at].drawn, what, seen)


def _lay_layers(page: Page, spec: Spec, cell: dict, frame: Rect, what: str, seen: list[LaidCell]) -> None:
    """Lay the parts a cell writes in `layers` over `frame`, the box its own part drew, each tagged `layer`.

    重ねる部品は書いた順に置き、`id` を書いた物は頁のマスの並びに足す (= 矢印が付く)。

    ⚠ **下の部品が描いた枠の外へ出さない。重ねる物どうしを重ねない。**出れば、どれがどれだけ出るかを言って止める
    (= 縮めない)。重ねる物どうしの重なりは、どちらが上かを書く人が決められないので止める。
    """
    placed: list[tuple[str, Rect]] = []
    for number, layer in enumerate(_listed(cell["layers"], "layers", what), start=1):
        where = f"{what}, layer {number}"
        part, rect, natural = _layer(page, spec, layer, frame, where)
        for other, taken in placed:
            if rect.overlaps(taken):
                raise PageTypeError(f"{where} lies over {other} — the parts laid over one part stand side by side, "
                                    "not on each other; move `at`, or make them narrower or lower")
        placed.append((f"layer {number}", rect))
        at = len(seen)
        seen.append(LaidCell(str(layer["id"]) if "id" in layer else None, rect, _blank(spec, layer, where), rect))
        with tagged(page, LAYER_TAG):
            drawn = place_cell(page, spec, layer, rect, natural, True, where, seen)
        if drawn is not None:
            seen[at] = _drawn(seen[at], drawn, layer)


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
    for number, backdrop in enumerate(_listed(backdrops, "backdrops", where), start=1):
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
        with _said(what, typed=False):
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
        grows[first[0]] = grows[first[0]] or (low is not None and _grows(page, cell))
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


def _listed(written, key: str, where: str) -> list:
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


def _blank(spec: Spec, cell: dict, what: str) -> bool:
    """Whether a cell holds nothing (= `text = ""`): space a link may cross, and words may stand over."""
    part = held(cell)
    return part.blank(part.read(spec, cell, what))


def _grows(page: Page, cell: dict) -> bool:
    """Whether a cell holds boxes that take the height their row has (= a part that fills its cell, or rows with one inside).

    頁の高さを使う資料 (= `box_height = "page"`) でだけ、カードと入れ物は字の分の高さで止まらない。自分の高さで立つ
    部品 (= `keeps_height`。木) の中は歩かない: 中にカードが在っても、部品は段の高さを使わないので、伸びた分が空く。
    """
    if page.theme.box_height != "page":
        return False
    part = held(cell)
    return part.traits.fills_cell or (not part.traits.keeps_height and any(
        _grows(page, inner) for rows in part.inner_rows(cell) for row in rows for inner in row["cells"]))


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
        laid.append((row, measured, height, weight, any(_grows(page, cell) for cell in cells)))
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
        with _said(where, typed=False):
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
    """
    sharing = [(number, entry) for number, entry in enumerate(laid, start=1) if entry[2] is None]
    if fitting or not sharing or left_over <= 0 or any("weight" in entry[0] for _number, entry in sharing):
        return laid
    wanted: dict[int, int] = {}
    for number, (_row, cells, _height, _weight, _grows) in sharing:
        try:
            heights = [natural if natural is not None else cell_fit(page, spec, cell, column.width,
                                                                    f"{where}: row {number}, cell {index}")
                       for index, (cell, column, natural) in enumerate(cells, start=1)]
        except (PageTypeError, PageFullError):
            return laid                              # 幅から高さを数えられない中身は、書いた比のまま (= 止めるのは描く時)
        if None in heights:
            return laid
        wanted[number] = max(max(heights), 1)
    if sum(wanted.values()) <= left_over:
        return laid
    return [(row, cells, height, float(wanted.get(number, weight)), grows)
            for number, (row, cells, height, weight, grows) in enumerate(laid, start=1)]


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
