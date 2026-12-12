"""One arrowhead of a road in a cell: `chevron = { name = "…", first = …, goal = …, reach = … }` (= `page.chevron`).

道のり (= `roadmap`) の矢羽根 1 つ。最初の 1 つは `first = true` (= 左が平ら)、ほかは左が切り欠きで、先が次の矢羽根の
切り欠きに入る。`goal = true` は到達点 (= 濃い地で、名前を一回り大きく置く。道の終わりなので `reach` は書けない)。
`reach` は先を隣のマスの頭まで伸ばす (= `true` は段のマスとマスの間 `gap_x`、`"s"`・`"m"`・`"l"` は段が `gap` に
書いた間と同じ名前)。見た目の 4 つ (`tone`・`icon`・`tentative`・`strong`) は箱や棒と同じ。

マスは矢羽根の高さまで使う (= 同じ段の矢羽根は一番高い名前に揃う)。矢羽根の中の字は幅から折り返し、入らなければ止まる。
"""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page
from ..core.part import Part, PartTraits, Room
from ..core.read import LOOK_KEYS, Spec, only_keys, read_style
from ..core.registry import PageTypeError

#: 矢羽根が書けるキー (= 名前・形の 2 つ・先の伸ばし方、見た目の 4 つ)
CHEVRON_KEYS = {"name", "first", "goal", "reach", *LOOK_KEYS}
#: `reach` が名前で書ける間 (= 使い方の `gap_s`・`gap_m`・`gap_l`)
REACH_NAMES = ("s", "m", "l")


class Chevron(Part):
    """One arrowhead the height its name needs (= the whole cell's height), its tip running on into the next cell if `reach` says so."""

    name = "chevron"
    traits = PartTraits(stops_short=True, narrows=True)

    def read(self, spec: Spec, cell: dict, what: str) -> dict:
        where = f"{what}, chevron"
        arrow = cell["chevron"]
        only_keys(arrow, CHEVRON_KEYS, where)
        if not str(arrow.get("name", "")).strip():
            raise PageTypeError(f"{where} has no `name` — an arrowhead says when it is")
        for key in ("first", "goal"):
            if not isinstance(arrow.get(key, False), bool):
                raise PageTypeError(f"{where}: `{key}` is true or false, not {arrow[key]!r}")
        reach = arrow.get("reach", False)
        if not isinstance(reach, bool) and reach not in REACH_NAMES:
            raise PageTypeError(f"{where}: `reach` is true (= to the next cell), or {' or '.join(map(repr, REACH_NAMES))} "
                                f"(= by the gap the row names), not {reach!r}")
        if reach is not False and arrow.get("goal"):
            raise PageTypeError(f"{where}: the goal is where the road ends — it takes no `reach`")
        return {**arrow, "style": read_style(spec, arrow, where, "accent" if arrow.get("goal") else "band")}

    def measure(self, page: Page, spec: Spec, read: dict, width: int, what: str) -> int | None:
        return _tall(page, read, width + _reach(page, read))

    def draw(self, page: Page, spec: Spec, read: dict, rect: Rect, what: str, room: Room) -> Rect | None:
        size = _size(page, read)
        page.chevron(Rect(rect.left, rect.top, rect.width + _reach(page, read), rect.height), str(read["name"]),
                     read["style"], shape="home" if read.get("first") else "chevron", size=size)
        return rect


def _size(page: Page, read: dict) -> float:
    """The size of the name: a goal's is a step larger."""
    sizes = page.theme.type
    return sizes.heading if read.get("goal") else sizes.stage


def _reach(page: Page, read: dict) -> int:
    """How far the tip runs past the cell: none, the gap between cells, or the gap `reach` names."""
    reach, spacing = read.get("reach", False), page.theme.spacing
    if reach is False:
        return 0
    return spacing.gap_x if reach is True else getattr(spacing, f"gap_{reach}")


def _tall(page: Page, read: dict, width: int) -> int:
    """The height the name takes inside an arrowhead `width` wide: its lines, an icon in front of them, and the pad.

    字が使える幅は、矢羽根の幅から切り欠きと先 (= 最初の物は先だけ) と左右の余白を引いた物。アイコンは名前の前に
    字の高さで置くので、そのぶん狭い。
    """
    theme, s = page.theme, page.theme.spacing
    size = _size(page, read)
    cut = s.chevron_point // 2 if read.get("first") else 2 * s.chevron_point
    room = max(width - cut - 2 * s.bar_pad_x, 1)
    room = max(room - (theme.line_height(size) + s.gap_s if read["style"].icon else 0), 1)
    return theme.wrapped_height(str(read["name"]), room, size, bold=True) + 2 * s.bar_pad_y
