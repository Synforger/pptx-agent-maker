"""The finite set of page shapes a deck may use.

**型を用意して「使ってください」にすると、使われない。**前の世代では頁の縦位置を
いくつか名前で持っていたが、頁は隣に自分の値を書き、名前のある位置のすぐ横に
名前のない値が積み上がった。読み手には、0.3mm のずれが重なった揺れとして届く。

ここでは頁が**型を選ぶことしかできない**。座標を書く口も、並びを変える口も無い。

頁の並びは 1 つしかない。書かなかった帯は取られないだけで、順序は動かない:

    題 → 条件の帯 → カード → **本体** → 表 → 読み方 → 結論の帯 → 出所

型が決めるのは**本体に何をどう置くか**だけで、カード・表・読み方・要点はどの型でも
添えられる。既に組まれたデッキ群を数えると、頁の中身は「絵が 1 枚か / 並ぶか / 無いか」
と「表と文を添えるか」でほとんど尽きていた ― 本体の形を型に、それ以外を付属にすると、
型は 7 つで足りた。8 つめの `timeline` は、絵で描いて貼ると文字が絵に焼き込まれて人が
直せなくなる頁 (= 期間 × レーンの計画) のために足した。9 つめの `roadmap` も同じ理由で、
到達点までの道のりを矢羽根の図形のまま組む。10 個めの `chart` も同じ ― 絵で貼ったグラフは、渡した
先で誰も数字を直せない。

    figure          絵 1 枚が本体
    figures         絵を横に並べる (= 条件ちがいの比較)
    figure_grid     絵を格子に並べる (= 対象 × 条件のような 2 軸)
    flow            段が左から右へ流れる (= 各段にノード、段の下に分かったこと)
    roadmap         到達点までの段が矢羽根で左から右へ (= 各段の下に、その段で渡す物)
    timeline        期間が左から右、レーンが上から下 (= レーンの中に棒と印)
    chart           数字から描くグラフ (= 棒・縦棒・折れ線・積み上げ・滝グラフ。数字は deck の中)
    cards           カードの並びが本体 (= 今週の計画、まとめ。絵を 1 枚、札の下に置ける)
    board           表 1 枚が本体 (= 毎週積み上げる早見表)
    agenda          目次 (= 左に全項目、右にバケット。今いる章を強調する)

どの型にも無い組み方は `compose` (= `bodies/compose.py`) で書く。本体を段とマスの入れ子に割り、マスに
部品を 1 つ置く。部品には上の型も入る ― 型は組み方の短縮形で、組み方そのものではない。

⚠ **絵を持たなくてよいのは `agenda` (目次) と、頼んだ人が図は要らないと言った頁 (= `no_figure` に言葉を書く) だけ。** 頁の図解に数えるのは、絵・グラフ・`timeline` の棒・
`compose` や `arrange` の円の重なり (= 形で仕組みや関係を見せる物)。箱の中の文字・カード・表・文字の
箱を矢印や線でつないだ物 (= `flow`・`roadmap`・箱の輪・箱の木) は数えない。だから `board`・
`flow`・`roadmap` は 1 頁まるごとでは組めず、絵かグラフと並べる部品になる (= `figure`・`chart` の頁に
`table` を添える、`compose` のマスに絵かグラフと並べる)。`cards` は絵を
読む型で、`figure` を書かない `cards` の頁は図の規則が拒む。本文の頁がここを外せるようになると、
箱の中の文字だけの頁が戻ってくる (= 実際にそれで作った頁は全部差し戻された)。
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from ..geometry import Rect
from ..tokens import DEFAULT, Theme
from ..parts.page import Page
from .core.frame import centre_body, place_cards, place_legend, place_trailing, reserve_legend, reserve_trailing
from .core.read import MARKS, Spec
from .core.registry import check_keys, EXTRA_KEYS, FRAME_KEYS, OWNS, PageTypeError, TYPES
from . import bodies  # noqa: F401 (= 本体の file を読むと、その型が登録される)
from .bodies import chart


def names() -> list[str]:
    """Every type a page may ask for."""
    return sorted(TYPES)


def skeleton() -> list[str]:
    """The types allowed to carry no figure (= only `agenda`, the deck's own scaffolding)."""
    return sorted(name for name, spec in TYPES.items() if not spec[3])


def no_figure_reason(data: dict) -> str:
    """The words the person who asked for the page gave for leaving its figure out (= "" when the page does not).

    ⚠ **理由は 1 行の文字列だけ。**空・文字列でない値を通すと、書いた覚えのない頁が図の規則を外れる。
    """
    if "no_figure" not in data:
        return ""
    reason = data["no_figure"]
    if not isinstance(reason, str) or not reason.strip():
        raise PageTypeError(
            f"`no_figure` is {reason!r} — write the words of the person who asked for a page without a figure "
            '(= no_figure = "asked for the table alone"), or leave the key out'
        )
    return reason.strip()


def build(data: dict, asset: Callable[[str], Path], aspect: Callable[[Path], float],
          theme: Theme = DEFAULT) -> Page:
    """Turn one declaration into a page, refusing anything no type can hold."""
    name = str(data.get("type", "")).strip()
    if name not in TYPES:
        raise PageTypeError(
            f"unknown page type {name!r} — the deck may use only: {', '.join(names())}. "
            "A page that fits none of them means a type is missing; add one rather than "
            "placing shapes by hand."
        )
    filler, needs, takes, wants_figure = TYPES[name]
    owned = OWNS.get(name, frozenset())
    check_keys(name, data, needs, takes)
    left_out = no_figure_reason(data)
    # 頁が使い方を名指していれば、その大きさで組む (= 映す資料の途中に挟む、詰めた 1 枚)
    theme = theme.using(data.get("use"))

    title = data.get("title")
    if not title:
        raise PageTypeError(f"{name}: `title` is missing — every page says what it is")

    sticker = data.get("sticker", "")
    if not isinstance(sticker, str):
        raise PageTypeError(
            f"{name}: `sticker` is {sticker!r} — a page carries one sticker, written as its words "
            '(= sticker = "Draft")')

    page = Page(
        str(title), theme,
        kicker=str(data.get("kicker", "")),
        condition=str(data.get("condition", "")),
        conclusion=str(data.get("conclusion", "")),
        footer=str(data.get("footer", "")),
        sticker=sticker.strip(),
        needs_figure=wants_figure and not left_out,
    )
    spec = Spec(data, asset, aspect, theme)
    whole = page.body
    first = len(page.elements)
    # 添えのカードは本体の上に置く。カードが本体そのもの (= `cards` の型) は、型が自分の段に置く (= `owns`)
    area = whole if "cards" in owned else place_cards(page, spec, whole)
    area, trailing = reserve_trailing(page, spec, area, owned)
    area, legend = reserve_legend(page, spec, area)
    filler(page, spec, area)
    place_legend(page, legend, Rect(area.left, whole.top, area.width, area.bottom - whole.top))
    place_trailing(page, spec, trailing, owned)
    if theme.box_height == "middle":
        centre_body(page, whole, first)
    return page


def describe() -> str:
    """Every type and the keys each reads, from the registry itself (= never out of date)."""
    lines = ["page types (kind = \"declare\"):"]
    for name in names():
        _filler, needs, takes, figure = TYPES[name]
        needed = ", ".join(sorted(needs)) or "—"
        own = ", ".join(sorted(takes)) or "—"
        lines.append(f"  {name:<12} needs: {needed:<10} also reads: {own:<10}"
                     f"{'' if figure else '  (may carry no picture: the agenda)'}")
    lines.append(f"  on any type: {', '.join(sorted(EXTRA_KEYS))}")
    lines.append(f"  a chart: kind ({' | '.join(chart.KINDS)}), categories, series = [{{ name, values, tone, unit }}] "
                 'or data = "x.csv", highlight, unit, labels, totals (= of a waterfall), '
                 "callouts = [{ at, series, text }], bare (= bars alone: no numbers, no value axis), "
                 "notes (= a bar chart's one line under each name), "
                 'axis = "log", ticks = [1, 10, 100, …] (= a bar chart on a log axis: the bars stand on the first tick)')
    lines.append('  columns and a line: kind = "column" or "line", series = [{ name, values, kind = "column" | "line", '
                 'on = "y2" (= a line on the second value axis, on the right) }], y2 (= the name of that axis), x, y')
    lines.append(f'  a pie, a donut: kind = "pie" | "donut", categories (= the slices, at most {chart.MOST_SLICES}), '
                 "series = [one { name, values }] or data, highlight, highlight_tone")
    lines.append('  on a chart of categories: percent = true (= stacked columns or areas to 100%), '
                 'target = [{ value, name }] (= a line across a column, line or area chart), '
                 'a series\' error = a number or one for each category (= error bars on a bar, column or line) and trend = '
                 '"linear" | "exponential" | "logarithmic" | "polynomial" | "power" | "moving_average" (= a trendline on a column or line); '
                 'kind = "radar" (= one spoke for each category), kind = "bubble" (= points = [[x, y, size], …]), '
                 'kind = "histogram" (= series = [{ name, values = [the raw numbers] }], bins = how many intervals)')
    lines.append('  drawn with shapes, the numbers written as a table like any chart (series = [{ name, values }], categories): '
                 'treemap (= one rectangle for each category, its area its share), funnel (= one stage under another, as wide as '
                 'its value), heatmap (= a cell for each series and category, as deep as its value), gauge (= a half-ring dial for '
                 'each category, filled from `min` to `max` (= 0 to 100 unwritten)), boxplot (= five series in order: the smallest, the first quartile, the median, '
                 'the third quartile, the largest), sankey (= each series a node a flow leaves, each category a node it enters, the '
                 'value the flow), stock (= four series in order: opening, high, low, closing)')
    lines.append('  a scatter:   kind = "scatter", x, y (= the names of its axes), '
                 'series = [{ name, points = [[x, y] or [x, y, "its name"], …], tone }] or data = "x.csv", '
                 "highlight, grid")
    lines.append('  a strip:     kind = "strip", axis = "log", ticks = [1, 10, 100, …] (= powers of ten), '
                 "categories = [rows], notes = [one line for each row], series = [{ name, values = [[a row's numbers], …], "
                 "tone }], median, highlight, legend")
    lines.append("  a table's cell: its words, or one mark — { harvey = 0 to 4 } (= quarters filled) "
                 f"or {{ mark = {' | '.join(MARKS)} }} — or its words on a ground as deep as its value: "
                 "{ text, shade = 0 to 4 }")
    lines.append('  a table from a file: table = { data = "x.csv" (= its first row is the heading row), '
                 'columns = [the headings to keep, in the order to show], '
                 'cells = [{ row = "its first cell", column = "its heading", after = "words put after the value" '
                 'or text = "words in place of it" }] }')
    lines.append(f"  the frame:   {', '.join(sorted(FRAME_KEYS - {'type', 'kind'}))}")
    return "\n".join(lines)
