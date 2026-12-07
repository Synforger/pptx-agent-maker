"""The legend of the grounds a page uses, set down a cell (= `legend = true` on one cell of a page).

中身は頁の下の凡例と同じ (= 案件が `[theme.grounds]` に名付けた地のうち、この頁が使う物と、点線の言葉)。
そのマスを持つ頁は、頁の下の凡例を出さない。
"""

from __future__ import annotations

from ...geometry import Rect
from ...parts.page import Page, PageFullError
from ..core.frame import Legend as LegendNames
from ..core.frame import legend_of
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec
from ..core.registry import PageTypeError


class Legend(Part):
    """The names of the grounds, one under another, the height they take."""

    name = "legend"
    traits = PartTraits(keeps_height=True, stops_short=True, narrows=True)

    def read(self, spec: Spec, cell: dict, what: str) -> bool:
        if cell["legend"] is not True:
            raise PageTypeError("`legend` is true (= the cell holds the legend of the grounds this page uses), "
                                f"not {cell['legend']!r}")
        return True

    def measure(self, page: Page, spec: Spec, read: bool, width: int, what: str) -> int | None:
        legend = _legend(page, spec)
        if page.legend_width(legend.names, dotted=legend.dotted) > width:
            raise PageFullError(f"the legend needs {page.legend_width(legend.names, dotted=legend.dotted)} EMU of "
                                f"width and the cell has {width} — a wider cell, or shorter names; nothing will shrink")
        return page.legend_height(width, legend.names, dotted=legend.dotted, down=True)

    def draw(self, page: Page, spec: Spec, read: bool, rect: Rect, what: str, room: Room) -> Rect | None:
        legend = _legend(page, spec)
        page.legend(room.stood, legend.names, dotted=legend.dotted, down=True)
        return room.stood


def _legend(page: Page, spec: Spec) -> LegendNames:
    """What a legend cell lists: the grounds the project named that this page uses, and the words of the dotted line."""
    legend = legend_of(page, spec)
    if not legend.names:
        raise PageTypeError("`legend = true` lists the grounds this page uses that the project named in "
                            "[theme.grounds], and this page uses none — drop the cell")
    return legend
