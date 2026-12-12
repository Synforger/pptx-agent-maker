"""A sankey: nodes in columns, joined by ribbons as thick as the flow between them.

Called by `place_chart` (= `drawn.DRAWN_KINDS["sankey"]`). The flows are the table of numbers: each series is a node a flow leaves,
each category is a node a flow enters, and the value is how much goes from the series to the category (= 0 is no flow). A name
written as a series and as a category is one node, which a flow enters and leaves (= a sankey of more than two columns). A ribbon is a
polygon whose two edges are S-curves drawn as short straight edges; its colour is the pale tint of the node it leaves.
"""

from __future__ import annotations

from dataclasses import dataclass

from .....geometry import Rect, cm, pt
from .....parts.page import Page, PageFullError
from ....core.read import Spec
from ....core.registry import PageTypeError
from ..numbers import standing_colour
from .draw import tile, words
from .read import Numbers, mix, name_the_highlight, read_numbers

KIND = "sankey"
#: 帯の縁を折れ線で描く時の、縁 1 本あたりの辺の数
RIBBON_STEPS = 24
#: 帯の色: 出る節の色を紙の色へこの割合だけ寄せた薄い色
TINT_SHARE = 0.7


@dataclass(frozen=True)
class _Node:
    """One node: where it stands (= its column), how much flows through it, and where it was laid."""

    name: str
    column: int
    amount: float
    top: int = 0
    height: int = 0


def place_sankey(page: Page, spec: Spec, written: dict, rect: Rect, what: str, look: dict) -> None:
    """Draw the flows as ribbons between nodes, the node `highlight` names (and the ribbons that touch it) in the accent.

    ⚠ **流れは値が 0 より大きい所だけ。**負の値と、自分へ戻る流れ・輪になる流れは止める (= 列が決まらない)。
    ⚠ **節の名前が収まらない・節が低すぎて名前が隣と重なる時は止める** (= 小さい節は、まとめるか名前を外す)。
    """
    numbers = read_numbers(spec, written, what, kind=KIND)
    flows = _flows(numbers, what)
    names = [*(name for name, _row in numbers.series), *(c for c in numbers.categories
                                                          if c not in {name for name, _row in numbers.series})]
    name_the_highlight(numbers.highlight, tuple(names), what, of="node")
    columns = _columns(names, flows, what)
    theme, palette = page.theme, page.theme.palette
    s = theme.spacing
    nodes = {name: _Node(name, columns[name], max(sum(v for (a, _b), v in flows.items() if a == name),
                                                   sum(v for (_a, b), v in flows.items() if b == name)))
             for name in names}
    count = max(columns.values()) + 1
    label = {name: _label(numbers, node) for name, node in nodes.items()}
    left_margin = _widest(page, [text for name, text in label.items() if nodes[name].column == 0]) + s.gap_s
    right_margin = _widest(page, [text for name, text in label.items() if nodes[name].column == count - 1]) + s.gap_s
    wide = s.gap_m
    x0, x1 = rect.left + left_margin, rect.right - right_margin - wide
    if x1 - x0 < count * 4 * wide:
        raise PageFullError(f"{what}: the names leave the nodes {max(x1 - x0, 0) / cm(1):.1f} cm across for {count} "
                            "columns — more room, shorter names, or `labels = false`")
    placed = _stack(page, nodes, count, rect, what, label)
    x = {column: round(x0 + (x1 - x0) * column / (count - 1)) for column in range(count)}
    standing = numbers.highlight
    colour = lambda name: standing_colour(page, numbers.highlight_tone) if name == standing else palette.muted  # noqa: E731
    ribbons = _ribbons(placed, flows)
    # 目立たせる節に触れる帯を上に重ねる (= 灰の帯の下に隠れない)
    for (source, target), (start, end, thick) in sorted(ribbons.items(), key=lambda item: standing in item[0]):
        tint = mix(colour(standing if standing in (source, target) else source), palette.paper, TINT_SHARE)
        _ribbon(page, x[placed[source].column] + wide, start, x[placed[target].column], end, thick, tint)
    for name, node in placed.items():
        tile(page, Rect(x[node.column], node.top, wide, node.height), colour(name))
        _name(page, node, label[name], x[node.column], wide, palette.ink)


def _flows(numbers: Numbers, what: str) -> dict[tuple[str, str], float]:
    """The flows written: (from, to) → how much, the ones above 0 (= the table's zeroes are no flow)."""
    flows: dict[tuple[str, str], float] = {}
    for source, row in numbers.series:
        for target, value in zip(numbers.categories, row):
            if value < 0:
                raise PageTypeError(f"{what}: the flow from {source!r} to {target!r} is below 0 — a ribbon has a width")
            if value > 0:
                if source == target:
                    raise PageTypeError(f"{what}: {source!r} flows into itself — a sankey runs one way, left to right")
                flows[(source, target)] = value
    if not flows:
        raise PageTypeError(f"{what}: every flow is 0 — a sankey draws what flows")
    return flows


def _columns(names: list[str], flows: dict[tuple[str, str], float], what: str) -> dict[str, int]:
    """The column of each node: one past the farthest node that flows into it; a node nothing leaves stands in the last."""
    column = {name: 0 for name in names}
    waiting = {name: sum(1 for (_a, b) in flows if b == name) for name in names}
    queue = [name for name in names if not waiting[name]]
    seen = 0
    while queue:
        name = queue.pop(0)
        seen += 1
        for (source, target) in flows:
            if source == name:
                column[target] = max(column[target], column[name] + 1)
                waiting[target] -= 1
                if not waiting[target]:
                    queue.append(target)
    if seen != len(names):
        raise PageTypeError(f"{what}: the flows go round in a circle — a sankey runs one way, left to right")
    last = max(column.values())
    leaving = {a for (a, _b) in flows}
    return {name: (column[name] if name in leaving else last) for name in names}


def _label(numbers: Numbers, node: _Node) -> str:
    """The words of a node: its name, and under it how much flows through it."""
    return f"{node.name}\n{numbers.figure(node.amount)}" if numbers.labels else node.name


def _stack(page: Page, nodes: dict[str, _Node], count: int, rect: Rect, what: str,
           label: dict[str, str]) -> dict[str, _Node]:
    """Lay the nodes of each column from the top, in the order written, all at one scale, each column centred up and down."""
    theme, s = page.theme, page.theme.spacing
    by_column = [[node for node in nodes.values() if node.column == column] for column in range(count)]
    scale = min((rect.height - (len(column) - 1) * s.gap_m) / sum(node.amount for node in column)
                for column in by_column)
    if scale <= 0:
        raise PageFullError(f"{what}: a column of {max(len(c) for c in by_column)} nodes leaves them no height — "
                            "more room, or fewer nodes")
    placed: dict[str, _Node] = {}
    for column in by_column:
        used = sum(round(node.amount * scale) for node in column) + (len(column) - 1) * s.gap_m
        top = rect.top + (rect.height - used) // 2
        for node in column:
            height = max(round(node.amount * scale), 1)
            room = height + s.gap_m
            need = theme.line_height() * (label[node.name].count("\n") + 1)
            if room < need:
                raise PageFullError(f"{what}: the node {node.name!r} is {height / pt(1):.0f} pt high, and its name "
                                    "would run into the next — fold the smallest nodes, or `labels = false`")
            placed[node.name] = _Node(node.name, node.column, node.amount, top, height)
            top += height + s.gap_m
    return placed


def _ribbons(placed: dict[str, _Node], flows: dict[tuple[str, str], float]) -> dict[tuple[str, str], tuple[int, int, int]]:
    """Each flow's place on its two nodes: (top at the node it leaves, top at the node it enters, its thickness).

    A node's ribbons are stacked from its top in the order of the nodes at their other ends (= ribbons that go to
    nodes above start above, so they cross as little as they can).
    """
    order = {name: index for index, name in enumerate(placed)}
    scale = {name: node.height / node.amount for name, node in placed.items()}
    start, end, thick = {}, {}, {}
    for name, node in placed.items():
        leaving = sorted((b for (a, b) in flows if a == name), key=lambda b: (placed[b].column, placed[b].top, order[b]))
        offset = node.top
        for target in leaving:
            thick[(name, target)] = max(round(flows[(name, target)] * scale[name]), 1)
            start[(name, target)] = offset
            offset += thick[(name, target)]
        entering = sorted((a for (a, b) in flows if b == name), key=lambda a: (placed[a].top, order[a]))
        offset = node.top
        for source in entering:
            end[(source, name)] = offset
            offset += max(round(flows[(source, name)] * scale[name]), 1)
    return {link: (start[link], end[link], thick[link]) for link in flows}


def _ribbon(page: Page, left: int, start: int, right: int, end: int, thick: int, colour: str) -> None:
    """A ribbon from `left` to `right`: its top edge an S-curve from `start` to `end`, its bottom edge the same, `thick` lower."""
    curve = [(left + round((right - left) * step / RIBBON_STEPS),
              start + round((end - start) * _smooth(step / RIBBON_STEPS))) for step in range(RIBBON_STEPS + 1)]
    page.polygon(curve + [(x, y + thick) for x, y in reversed(curve)], colour)


def _smooth(share: float) -> float:
    """A smooth step from 0 to 1 (= flat at both ends, so a ribbon leaves and enters its nodes level)."""
    return share * share * (3 - 2 * share)


def _widest(page: Page, texts: list[str]) -> int:
    """The width the widest line of these words needs, with the box's own margins."""
    theme = page.theme
    return max(theme.width(line) for text in texts for line in text.split("\n")) + 2 * theme.spacing.text_inset


def _name(page: Page, node: _Node, text: str, left: int, wide: int, colour: str) -> None:
    """A node's words: at the left of the first column's nodes, at the right of all the others'."""
    theme, s = page.theme, page.theme.spacing
    width, height = _widest(page, [text]), theme.line_height() * (text.count("\n") + 1)
    top = node.top + (node.height - height) // 2
    if node.column == 0:
        words(page, Rect(left - s.gap_s - width, top, width, height), text, colour, align="right")
    else:
        words(page, Rect(left + wide + s.gap_s, top, width, height), text, colour, align="left")
