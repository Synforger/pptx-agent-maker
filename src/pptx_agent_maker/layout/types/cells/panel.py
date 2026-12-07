"""A panel in a cell: a box with a heading that holds rows of cells of its own (= `panel = { heading, rows }`).

中の段は、段とマスの組み方をそのまま使う (= `core/rows.py`)。中のマスの `id` も `links` に使える。入れ物の高さは、
見出しの分と中の段の高さの合計。中に絵や型の段が在れば、入れ物は残りを取る。

⚠ **濃い地の箱の中へ、字を直に置かない。**塗りのカードの資料で、差し色などの役の箱は地が濃く、字は紙の色で
置く。中へ直に置く文章・要点・表・グラフ・声・並べ方の字は本文の色や灰なので、読めない (= 検査が後から
言うことになる)。許すのは、自分の地を持つ物 (= カード・入れ物・コードの枠) と、名の無い絵だけ。
"""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page
from ...parts.page import Panel as PanelBox
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec, read_panel
from ..core.registry import PageTypeError
from ..core.rows import bare, rows_height, stack


class Panel(Part):
    """A box that holds rows: the height of its heading and its rows, or what is left when a row inside shares it."""

    name = "panel"
    traits = PartTraits(stops_short=True, narrows=True, fills_cell=True, obstacle_is_drawn=True, aligns_beside=True,
                        grounds_inside=True)

    def read(self, spec: Spec, cell: dict, what: str) -> tuple[PanelBox, list]:
        return read_panel(spec, cell["panel"], f"{what}, panel"), cell["panel"]["rows"]

    def measure(self, page: Page, spec: Spec, read: tuple[PanelBox, list], width: int, what: str) -> int | None:
        panel, rows = read
        s = page.theme.spacing
        inside = max(width - 2 * s.pad, 1)
        held = rows_height(page, spec, rows, inside, f"{what}, panel")
        if held is None:
            return None
        return held + page.panel_head(panel, inside) + 2 * s.pad

    def draw(self, page: Page, spec: Spec, read: tuple[PanelBox, list], rect: Rect, what: str,
             room: Room) -> Rect | None:
        panel, rows = read
        box = rect if room.own_row or page.theme.box_height == "page" else room.stood
        where = f"{what}, panel"
        if not page.reads_ink(panel.style):
            found = bare(spec, rows, where)
            if found:
                raise PageTypeError(
                    f"{where}: a {found} stands straight on the ground of this panel, which is deep in this look "
                    f"(= tone {panel.style.tone!r}), and the ink of the body does not read on it — put it in a card, "
                    "give the panel a pale tone, or set the deck's `card_look` to \"outlined\"")
        stack(page, spec, rows, page.panel(box, panel), where, room.seen)
        return box

    def own_ground(self, read: tuple[PanelBox, list]) -> bool:
        return True

    def inner_rows(self, cell: dict) -> list[list]:
        panel = cell.get("panel")
        rows = panel.get("rows") if isinstance(panel, dict) else None
        return [rows] if isinstance(rows, list) and rows else []

    def with_inner_rows(self, cell: dict, rows: list[list]) -> dict:
        (inside,) = rows
        return {**cell, "panel": {**cell["panel"], "rows": inside}}
