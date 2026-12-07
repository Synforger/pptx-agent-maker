"""Stages left to right, each holding its nodes — or, turned, stages top to bottom.

ノードは字の下に段 (= `rows`。compose の頁と同じ書き方) を持てる。ノードは自分の中身の高さで積まれ、残りの高さを
配る先が無いので、中の段は `fitting` で数える (= 絵は幅 ÷ 縦横比。`core/rows.py`)。本体に入りきらない時は、幅から
高さを決めた段 (= 中の絵) だけを縮める。足りない量を、縮められる分 (= 箱の高さと、絵に 0 を配った時の高さの差) の
比で配る。配る先は、右向きの流れ図では段ごとのノード、行を揃えた流れ図 (`align_rows`) では行、下向きの流れ図では
段 (= 横に並ぶノードは同じ高さなので、その中で一番縮められないノードが段の縮められる分を決める)。幅から高さを
決められない部品 (= グラフ・輪・重なり・型) は止める。
ノードの中の `id` も止める (= 流れ図はノードの中のマスへ矢印を引かない)。
"""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page, PageFullError
from ..core.frame import legend_cells
from ..core.read import Spec, read_box
from ..core.registry import PageTypeError, register
from ..core.rows import Box, fitted_box_height, place_box
from ..core.stack import aligned_rows, card_height, fill_stacks, place_stack, spread, stage_stacks, stood

#: 流れの向き。`right` は段を左から右 (= 既定)、`down` は段を上から下
DIRECTIONS = ("right", "down")


@register("flow", needs=["stages"], takes=["align_rows", "direction"])
def _flow(page: Page, spec: Spec, area: Rect) -> None:
    """Stages left to right, each holding its nodes, each with what is settled below.

    `direction = "down"` は、段を上から下へ並べる (= `_down`。段の中のノードは横に並び、2 つ以上なら
    そこが分岐になる)。

    `align_rows = true` は、同じ順番のノードを段をまたいで横に揃える (= 行が「誰の仕事か」の
    ような意味を持つ頁のため。行の高さはその行で一番高いノードに合わせる)。書かなければ、
    ノードは段ごとに自分の言葉の高さで積まれる。

    ⚠ **段の間の向きは文字で置く** (= `marker`)。矢印のプリセット 1 つで PowerPoint が
    修復を言い出した実例がある。
    """
    stages = spec.get("stages")
    if len(stages) < 2:
        raise PageTypeError("flow: a flow needs at least two stages")
    direction = spec.get("direction", "right")
    if not isinstance(direction, str) or direction not in DIRECTIONS:
        raise PageTypeError(
            f"flow: `direction` is {direction!r} — a flow runs {' or '.join(repr(way) for way in DIRECTIONS)}")
    if direction == "down":
        _down(page, spec, stages, area)
        return
    aligned = aligned_rows(spec, "flow")

    weights: list[float] = []
    for index in range(len(stages)):
        if index:
            weights.append(0.18)
        weights.append(1.0)
    columns = area.columns(weights, gap=page.theme.spacing.gap_s)

    # ノードの高さは**そのノードの言葉**で決め、段ごとに積む。積んだ高さの最大に全段を
    # 揃えるので、列の下端は揃いながら、1 つしかない段が 2 つ分の空きを抱えることもない。
    gap = page.theme.spacing.gap_s
    wide = columns[0].width
    stacks, stack = stage_stacks(page, spec, stages, wide, aligned, "flow",
                                 read_node=lambda item, where: _node(spec, item, where),
                                 node_height=lambda node, width: _node_height(page, spec, node, width))
    stage_size = page.theme.type.stage
    head_height = max(page.theme.wrapped_height(str(stage["name"]), wide, stage_size, bold=True)
                      for stage in stages)
    # 段の下の 1 行も頁の中身なので、本文の大きさで置く (= 脚注の大きさにしない)
    settled_height = max(
        (page.theme.wrapped_height(str(stage["settled"]), wide - 2 * page.theme.spacing.text_inset)
         for stage in stages if stage.get("settled")), default=0)
    wanted = head_height + gap + stack + (gap + settled_height if settled_height else 0)
    if wanted > area.height:
        room = area.height - (wanted - stack)
        capped = _capped_rows if aligned else _capped
        stacks, stack = capped(page, spec, stacks, stack, room, wide)
        wanted = head_height + gap + stack + (gap + settled_height if settled_height else 0)
    if wanted > area.height:
        raise PageFullError(
            f"this flow needs {wanted} EMU of height and the body has {area.height} — "
            "shorten the nodes or split the stages across two pages; it will not shrink"
        )

    # 字の高さの資料では、ここは何もしない。頁の高さを使う資料では、ノードが残りの高さを分け合う
    stacks, stack = fill_stacks(page, stacks, stack, area.height - (wanted - stack), aligned)

    for index, (stage, column_nodes) in enumerate(zip(stages, stacks)):
        column = columns[index * 2]
        head, rest = column.split_top(head_height, gap=gap)
        page.stage(head, str(stage["name"]))
        body, after = rest.split_top(stack, gap=gap)
        if index:
            # 向きはノードの並びの高さに置く (= 段の名前の横に浮かせない)
            between = columns[index * 2 - 1]
            page.marker(Rect(between.left, body.top, between.width, body.height), "→")
        place_stack(page, body, column_nodes, place_node=lambda rect, node: _place_node(page, spec, node, rect))
        if stage.get("settled") and settled_height:
            page.note(after.split_top(settled_height)[0], str(stage["settled"]))


def _down(page: Page, spec: Spec, stages: list, area: Rect) -> None:
    """Stages top to bottom: the nodes of a stage side by side, its name at its left, an arrow between two.

    左から右の流れ図を転置した形。**段の中のノードは横に並ぶ** ― 1 つなら段の幅いっぱい、2 つ以上なら
    等分で、そこが横への分岐になる (= 分岐と合流は、段ごとのノードの数で書く)。

    * 段の名前は左の列に、1 行で立つ。列の幅は、いちばん長い名前の幅 (= 比では決めない)
    * 段の高さは、その段でいちばん高いノードの高さ (= 横に並ぶノードは同じ高さに揃う)
    * 段の下の 1 行 (= `settled`) は、その段のノードの下に置く
    * 段と段の間に、向きの字を 1 つ (= 高さは、その字 1 行ぶん)

    ⚠ **収まらない流れは止まる** (= 字は縮めない)。縮むのはノードの中の絵だけで、足りない量を段ごとの縮められる
    分の比で配る。それでも入らなければ、段を減らすか、2 頁に分ける。
    """
    theme, s = page.theme, page.theme.spacing
    if "align_rows" in spec.data:
        raise PageTypeError(
            "flow: `align_rows` lines up the nodes of a flow that runs right — in one that runs down, "
            "the nodes of a stage already share its height")
    gap = s.gap_s
    named = max(theme.width(str(stage["name"]), theme.type.stage, bold=True) for stage in stages)
    if named + s.gap_m >= area.width:
        raise PageFullError("flow: the names of the stages leave their nodes no room — shorter names")
    names, nodes_area = area.columns([named, area.width - named - s.gap_m], gap=s.gap_m)

    rows = []
    floors: list[int] = []                 # 段ごとの、ノードの中の絵に 0 を配った時の高さ (= 縮められる下限)
    for number, stage in enumerate(stages, start=1):
        nodes = [_node(spec, node, f"flow: stage {number}, node {index}")
                 for index, node in enumerate(stage.get("nodes", []), start=1)]
        if not nodes:
            raise PageTypeError(f"flow: stage {stage['name']!r} has no nodes")
        if any(node.rows for node in nodes):
            widths = Rect(0, 0, nodes_area.width, 1).columns(len(nodes), s.gap_m)
            tall = max(_node_height(page, spec, node, column.width) for node, column in zip(nodes, widths))
            floors.append(max(_least(page, spec, node, column.width) for node, column in zip(nodes, widths)))
        else:
            tall = card_height(page, [node.card for node in nodes], nodes_area.width, len(nodes))
            floors.append(tall)
        settled = str(stage["settled"]) if stage.get("settled") else ""
        under = theme.wrapped_height(settled, nodes_area.width - 2 * s.text_inset) if settled else 0
        rows.append((str(stage["name"]), nodes, tall, settled, under))

    arrow = theme.line_height(theme.type.marker)
    wanted = (sum(tall + (gap + under if under else 0) for _n, _c, tall, _s, under in rows)
              + (len(rows) - 1) * (arrow + 2 * gap))
    cut = _cut([tall for _n, _c, tall, _s, _u in rows], floors, wanted - area.height) if wanted > area.height else None
    if cut is not None:
        rows = [(name, nodes, tall, settled, under) for (name, nodes, _tall, settled, under), tall in zip(rows, cut)]
        wanted = area.height
    if wanted > area.height:
        raise PageFullError(
            f"this flow needs {wanted} EMU of height and the body has {area.height} — "
            "fewer stages, shorter nodes, or two pages; it will not shrink")

    if theme.box_height == "page" and wanted < area.height:
        # 頁の高さを使う資料では、段が残りの高さを分け合う (= 字の分の高さに、等しい取り分を足す)
        rows = [(name, nodes, tall + more, settled, under)
                for (name, nodes, tall, settled, under), more in zip(rows, spread(area.height - wanted, len(rows)))]

    top = area.top
    for index, (name, nodes, tall, settled, under) in enumerate(rows):
        if index:
            page.marker(Rect(nodes_area.left, top + gap, nodes_area.width, arrow), "↓")
            top += arrow + 2 * gap
        # ⚠ 段の名前は折り返さない 1 行の名前として置く。列の幅は字の幅ちょうどなので、折り返す枠に
        # 入れると、焼いた絵で 1 文字ずつ縦に折れた
        page.label(Rect(names.left, top, names.width, tall), name, size=theme.type.stage, bold=True)
        across = Rect(nodes_area.left, top, nodes_area.width, tall)
        if any(node.rows for node in nodes):
            for node, column in zip(nodes, across.columns(len(nodes), s.gap_m)):
                _place_node(page, spec, node, column)
        else:
            page.boxes(across, [node.card for node in nodes])
        top += tall
        if under:
            page.note(Rect(nodes_area.left, top + gap, nodes_area.width, under), settled)
            top += gap + under


def _node(spec: Spec, item, where: str) -> Box:
    """One node of a flow: its words, and the rows it holds under them (= [] for none)."""
    card, rows = read_box(spec, item, where, holds_rows=True)
    no_legend(spec, rows, where, "node")
    return Box(card, rows, where)


def no_legend(spec: Spec, rows: list, where: str, box: str) -> None:
    """Stop a legend cell in the rows a box of a page type holds (= `box` names it: a node, a bar).

    ⚠ **型の箱の中に凡例のマスを置かない。**頁の凡例の数え方は型の中まで歩かないので、頁の下にも同じ凡例が出て
    2 度並ぶ。呼ぶのは流れ図のノードと線表の棒。
    """
    if rows and legend_cells(Spec({"rows": rows}, spec.asset, spec.aspect, spec.theme)):
        raise PageTypeError(f"{where}: a legend cell inside a {box} would list the grounds a second time, under the page "
                            "too — the legend stands under the page, or in a cell of a compose page")


def _node_height(page: Page, spec: Spec, node: Box, width: int) -> int:
    """How tall a node stands at `width`: its words, and its rows counted by what they fit (= never the rest)."""
    return fitted_box_height(page, spec, node, width)


def _capped(page: Page, spec: Spec, stacks: list, stack: int, room: int, wide: int) -> tuple[list, int]:
    """The stacks of a flow that runs right with each stage taller than `room` brought down to it, as far as they can be.

    縮めるのは、幅から高さを決めた段 (= 中の絵) だけで、縮められる分 (= 箱の高さと、その段に 0 を配った時の高さの差) に
    比例して分ける。縮めきっても入らない段は、そのまま残す (= 呼ぶ側が止める)。
    """
    gap = page.theme.spacing.gap_s
    capped = []
    for column in stacks:
        over = stood([tall for _node, tall in column], gap) - room
        cut = _cut([tall for _node, tall in column], [_least(page, spec, node, wide) for node, _tall in column],
                   over) if over > 0 else None
        capped.append(column if cut is None else [(node, tall) for (node, _tall), tall in zip(column, cut)])
    return capped, max(stood([tall for _node, tall in column], gap) for column in capped)


def _capped_rows(page: Page, spec: Spec, stacks: list, stack: int, room: int, wide: int) -> tuple[list, int]:
    """The stacks of a flow whose rows line up, brought down to `room` row by row, as far as they can be.

    行は段をまたいで同じ高さなので、縮める単位は行。行の縮められる分は、行の高さと、その行のノードの下限の最大の差
    (= 一番縮められないノードが決める)。入らなければ、そのまま返す (= 呼ぶ側が止める)。
    """
    gap = page.theme.spacing.gap_s
    count = max(map(len, stacks))
    heights = [next(column[index][1] for column in stacks if index < len(column)) for index in range(count)]
    floors = [max(_least(page, spec, column[index][0], wide) for column in stacks if index < len(column))
              for index in range(count)]
    cut = _cut(heights, floors, stack - room)
    if cut is None:
        return stacks, stack
    return [[(node, cut[index]) for index, (node, _tall) in enumerate(column)] for column in stacks], stood(cut, gap)


def _cut(heights: list[int], floors: list[int], over: int) -> list[int] | None:
    """Heights brought down by `over` in all, each by its share of what it can give above its floor.

    縮められる分 (= 高さ − 下限) の比で配る。足りなければ None (= 縮めきっても入らない)。
    """
    gives = [tall - floor for tall, floor in zip(heights, floors)]
    if sum(gives) < over:
        return None
    cuts = [over * give // sum(gives) for give in gives]
    # 割り切れずに残った分は、縮められる最後の箱が持つ
    last = max(index for index, give in enumerate(gives) if give)
    cuts[last] += over - sum(cuts)
    return [tall - cut for tall, cut in zip(heights, cuts)]


def _least(page: Page, spec: Spec, node: Box, width: int) -> int:
    """How low a node may be brought (= its words and the rows of their own height, the rows a picture takes at none)."""
    return fitted_box_height(page, spec, node, width, least=True)


def _place_node(page: Page, spec: Spec, node: Box, rect: Rect) -> None:
    """Draw one node in `rect`: its box and words, and the rows it holds laid out under them."""
    if not node.rows:
        page.boxes(rect, [node.card])
        return
    seen: list = []
    place_box(page, spec, node, rect, seen, fitting=True)
    named = [name for name, _cell, _blank, _ends in seen if name is not None]
    if named:
        raise PageTypeError(f"{node.where}: `id = {named[0]!r}` names a cell an arrow can reach, and a flow draws no "
                            "arrows to the cells inside its nodes — leave the `id` out")
