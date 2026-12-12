"""What any page may add around its body: cards above it, the legend, the table and the readings below."""

from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass, replace

from ...geometry import Rect
from ...parts.elements import Line
from ...parts.page import Page, PageFullError
from .part import holding
from .read import Spec
from .registry import PageTypeError
from .stack import card_height


def _named_grounds(data, names: tuple[str, ...]) -> set[str]:
    """Every ground a project named that this page's tables ask for, however deep they sit."""
    found: set[str] = set()
    if isinstance(data, dict):
        if str(data.get("tone", "")) in names:
            found.add(str(data["tone"]))
        for value in data.values():
            found |= _named_grounds(value, names)
    elif isinstance(data, list):
        for value in data:
            found |= _named_grounds(value, names)
    return found


def legend_names(page: Page, spec: Spec) -> list[str]:
    """The grounds a project named that this page uses, in the order `[theme.grounds]` writes them (= what a legend lists)."""
    used = _named_grounds(spec.data, page.theme.ground_names())
    return [name for name in page.theme.ground_names() if name in used]


@dataclass(frozen=True)
class Legend:
    """What a legend lists: the grounds a project named that the page uses, and what a dotted line means (= "" for no entry)."""

    names: list[str]
    dotted: str = ""


def legend_of(page: Page, spec: Spec) -> Legend:
    """The legend a page lists, with the words of its dotted line when it writes `dotted_legend`.

    `dotted_legend` は点線 (= `tentative = true` の矢印かカード) の意味の言葉。点線が無い頁に書いたら止める
    (= 意味を言う相手が無い)。凡例が出るかは、置く側 (= `reserve_legend` と凡例のマス) が見る。
    """
    words = spec.get("dotted_legend")
    if words is None:
        return Legend(legend_names(page, spec))
    if not isinstance(words, str) or not words.strip():
        raise PageTypeError(f"`dotted_legend` is the words that say what a dotted line means, not {words!r}")
    if not _has_tentative(spec.data):
        raise PageTypeError("`dotted_legend` says what a dotted line means, and this page has none — "
                            "write `tentative = true` on an arrow or a card, or drop the key")
    return Legend(legend_names(page, spec), words.strip())


def _has_tentative(data) -> bool:
    """Whether anything on the page is written `tentative = true`, however deep it sits."""
    if isinstance(data, dict):
        return data.get("tentative") is True or any(_has_tentative(value) for value in data.values())
    if isinstance(data, list):
        return any(_has_tentative(value) for value in data)
    return False


def legend_cells(spec: Spec) -> int:
    """How many cells of the page hold the legend (= `legend = true` on a cell of its rows, its grid, or rows inside a part)."""
    return (_legend_cells([{"cells": spec.get("cells")}]) + _legend_cells(spec.get("rows")))


def no_legend(spec: Spec, rows: list, where: str, box: str) -> None:
    """Stop a legend cell in the rows a box of a page type holds (= `box` names it: a node, a bar).

    ⚠ **型の箱の中に凡例のマスを置かない。**頁の凡例の数え方は型の中まで歩かないので、頁の下にも同じ凡例が出て
    2 度並ぶ。呼ぶのは流れ図のノードと線表の棒。
    """
    if rows and legend_cells(Spec({"rows": rows}, spec.asset, spec.aspect, spec.theme)):
        raise PageTypeError(f"{where}: a legend cell inside a {box} would list the grounds a second time, under the page "
                            "too — the legend stands under the page, or in a cell of a compose page")


def _legend_cells(lines) -> int:
    """The cells that hold the legend under these rows (a row is `{ cells = [ … ] }`), however deep they nest.

    読むのは段・マス・部品の箱ごとの中の段 (= 部品の `inner_rows`) だけ (= グラフの `legend` のような、マスの部品の
    中の同じ名前は数えない)。書き方の誤りは、組む側 (= `compose`) が言う。
    """
    found = 0
    for line in lines if isinstance(lines, list) else []:
        cells = line.get("cells") if isinstance(line, dict) else None
        for cell in cells if isinstance(cells, list) else []:
            if not isinstance(cell, dict):
                continue
            found += ("legend" in cell) + sum(_legend_cells(rows)
                                              for part in holding(cell) for rows in part.inner_rows(cell))
    return found


def reserve_legend(page: Page, spec: Spec, area: Rect) -> tuple[Rect, Legend | None]:
    """Keep a line under the body for the legend, when the page uses a ground a project named.

    ⚠ **色に意味を持たせたら凡例を置く** (= 作法)。書く人に任せると、色だけが意味を運ぶ頁が残る。
    消すのは `legend = false` を書いた頁と、凡例をマスに置いた頁 (= マスの `legend = true`)。並びは
    `[theme.grounds]` に書いた順で、どの頁でも同じ。

    ⚠ **名前が 1 つだけの凡例は、書かなければ出さない** (= 何も見分けていない)。名前の付いた地のカードだけを
    並べた頁に、その名前 1 つの凡例が出て、案件が頁ごとに `legend = false` を書いて消していた。1 つでも出したい
    頁は `legend = true` と書く。

    ⚠ **凡例が出ない頁の `dotted_legend` は止める** (= 言葉を書いても、どこにも出ない)。
    """
    shown = spec.get("legend")
    if shown is not None and not isinstance(shown, bool):
        raise PageTypeError(f"`legend` is true or false, not {shown!r}")
    legend = legend_of(page, spec)
    names = legend.names
    # 凡例をマスに置いた頁は、頁の下には出さない (= 同じ凡例を 2 度並べない)
    in_a_cell = legend_cells(spec) > 0
    left_out = shown is False or not names or (len(names) == 1 and shown is None)
    if legend.dotted and left_out and not in_a_cell:
        raise PageTypeError("`dotted_legend` goes into the legend, and this page shows none — it lists the grounds "
                            "a project named in [theme.grounds] (= two or more, or one with `legend = true`)")
    if in_a_cell or left_out:
        return area, None
    tall = page.legend_height(area.width, names, dotted=legend.dotted) + page.theme.spacing.gap_s
    if tall >= area.height:
        raise PageFullError(f"the legend alone needs {tall} EMU and the body has {area.height}")
    body, _rest = area.split_top(area.height - tall)
    return body, legend


def used_bottom(page: Page, area: Rect, since: int = 0) -> int:
    """How far down the things placed in an area reach (= its top, when nothing is in it).

    本体は渡された枠を使い切るとは限らない。下に続く物 (= 凡例、表、読み方) は、取っておいた場所の
    頭ではなく、本体が実際に使った所のすぐ下から置く。`since` は、数え始める要素の番号 (= 頁の `elements` の
    並びのここから後だけ。段の `snug` が、前の段が置いた物だけを数える)。
    """
    return max((element.rect.bottom for element in page.elements[since:]
                if area.top <= element.rect.top <= area.bottom), default=area.top)


def _lowered(value, by: int):
    """`value` moved down by `by` EMU: every rectangle in it, and the ends of a line."""
    if isinstance(value, Rect):
        return Rect(value.left, value.top + by, value.width, value.height)
    if isinstance(value, Line):
        value = replace(value, start=(value.start[0], value.start[1] + by), end=(value.end[0], value.end[1] + by))
    if is_dataclass(value):
        return replace(value, **{field.name: _lowered(getattr(value, field.name), by) for field in fields(value)})
    if isinstance(value, tuple) and any(is_dataclass(each) for each in value):
        return tuple(_lowered(each, by) for each in value)
    return value


def centre_body(page: Page, area: Rect, first: int) -> None:
    """Move what the body placed (= `page.elements[first:]`) down so it stands in the middle of `area`.

    `box_height = "middle"` の資料の本体を組んだ後に 1 度だけ呼ぶ。置かれた物の上端から下端までを 1 つの塊と
    して数え、`area` に対する余りを上と下に半分ずつ配る (= 塊の中の間隔は動かない)。余りが無い時、塊が
    `area` からはみ出している時は、何も動かさない ― 上へは動かさない。題・帯・足元は `first` より前に
    置かれているので動かない。
    """
    placed = page.elements[first:]
    if not placed:
        return
    top = min(element.rect.top for element in placed)
    bottom = max(element.rect.bottom for element in placed)
    by = area.top + (area.height - (bottom - top)) // 2 - top
    if by > 0:
        page.elements[first:] = [_lowered(element, by) for element in placed]


def place_legend(page: Page, legend: Legend | None, area: Rect) -> None:
    """Put the legend just under what the body actually used (= the cards above it included)."""
    if legend is None:
        return
    used = used_bottom(page, area)
    height = page.legend_height(area.width, legend.names, dotted=legend.dotted)
    page.legend(Rect(area.left, used + page.theme.spacing.gap_s, area.width, height), legend.names, dotted=legend.dotted)


def place_cards(page: Page, spec: Spec, area: Rect) -> Rect:
    """Cards above the body, only as tall as their own words (= the cards of the `cards` type are rows of its own: `bodies/skeleton.py`)."""
    if spec.get("cards") is None:
        return area
    cards = spec.cards()
    if not cards:
        raise PageTypeError("cards: the list is empty")
    columns = int(spec.get("card_columns", len(cards)))
    if columns < 1:
        raise PageTypeError("`card_columns` must be at least 1")
    lines = -(-len(cards) // columns)
    tall = card_height(page, cards, area.width, columns)
    wanted = tall * lines + page.theme.spacing.gap_m * (lines - 1)
    if wanted >= area.height:
        raise PageFullError(
            f"the cards alone need {wanted} EMU and the body has {area.height} — "
            "fewer cards, or shorter ones; they will not shrink"
        )
    band, rest = area.split_top(wanted, gap=page.theme.spacing.gap_m)
    for index, row in enumerate(band.rows(lines, gap=page.theme.spacing.gap_m)):
        page.boxes(row, cards[index * columns:(index + 1) * columns])
    return rest


def _below(page: Page, spec: Spec, width: int, owned: frozenset[str] = frozenset()) -> list[tuple[str, int, int]]:
    """What sits under the body, top to bottom: (what it is, the gap above it, its own height).

    ⚠ **取る側と置く側が、同じ並びを読む。**別々に勘定していた間は、本体のすぐ下の空き (= 広い方) を
    下の最初の物が表の時にしか数えず、要点や読み方だけの頁は、取った場所が置く場所より 0.3cm
    短かった (= 短いぶんは、次の物との空きに食い込んでいた)。

    ⚠ **表の高さは折り返しを勘定して測る。**行数だけで見積もっていた間は、長いラベルが
    2 段に折り返したぶん表が伸び、下に置いたはずの読み方を飲み込んだ。

    ⚠ **要点は、置くときと同じ行で測る。**配列を文字列に直して測っていた間は、何行あっても
    1 行ぶんしか取らず、置いた要点が下の読み方に重なった。
    """
    theme, s = page.theme, page.theme.spacing
    found: list[tuple[str, int]] = []
    if spec.get("table") is None and "table_columns" in spec.data:
        raise PageTypeError("table_columns: the page writes no `table` to share the columns of")
    if spec.get("table") is not None:
        rows = spec.rows()
        found.append(("table", theme.table_height(rows, theme.column_widths(rows, width, spec.table_columns(rows)))))
    if spec.get("points"):
        found.append(("points", theme.text_height("\n".join(_point_lines(spec)), width)))
    if spec.text("note"):
        found.append(("note", theme.text_height(spec.text("note"), width)))
    # 本体との間は広く、下に続く物どうしの間は狭く。型が自分の段に置く物 (= `owned`) は数えるだけで、返さない
    # (= その下に続く物は、型が置いた物の次として、狭い間で置く)
    return [(what, s.gap_m if index == 0 else s.gap_s, tall)
            for index, (what, tall) in enumerate(found) if what not in owned]


def reserve_trailing(page: Page, spec: Spec, area: Rect, owned: frozenset[str] = frozenset()) -> tuple[Rect, Rect | None]:
    """Keep room under the body for the table, the points and the reading (= as much as `_below` says).

    `owned` は、型が自分の段に置く物 (= 取っておかない)。"""
    reserve = sum(gap + tall for _what, gap, tall in _below(page, spec, area.width, owned))
    if not reserve:
        return area, None
    if reserve >= area.height:
        raise PageFullError(
            f"the table and the reading need {reserve} EMU and the body has "
            f"{area.height} — this is two pages, not one"
        )
    body, _rest = area.split_top(area.height - reserve)
    return body, area


def _point_lines(spec: Spec) -> list[str]:
    """The points a page hands over, one per line (= written as a list, or as lines of one string)."""
    points = spec.get("points")
    if not points:
        return []
    if isinstance(points, str):
        return [line for line in points.split("\n") if line.strip()]
    return [str(point) for point in points]


def place_trailing(page: Page, spec: Spec, area: Rect | None, owned: frozenset[str] = frozenset()) -> None:
    """Put the table, the points and the reading under whatever the body actually used (= `owned` ones the type placed itself)."""
    if area is None:
        return
    top = used_bottom(page, area)
    for what, gap, tall in _below(page, spec, area.width, owned):
        rect = Rect(area.left, top + gap, area.width, tall)
        if what == "table":
            rows = spec.rows()
            page.table(rect, rows, shares=spec.table_columns(rows))
        elif what == "points":
            page.points(rect, _point_lines(spec))
        else:
            # 読み方はいつも最後で、残りを全部使う (= 本体が枠を使い切らなかった頁では、取ったより広い)。
            # 本体を縦の中央に置く資料では、字の分だけ (= 塊の下端が読み方の字の下端になる)
            reach = tall if page.theme.box_height == "middle" else max(area.bottom - rect.top, tall)
            rect = Rect(rect.left, rect.top, rect.width, reach)
            page.note(rect, spec.text("note"))
        top = rect.bottom
