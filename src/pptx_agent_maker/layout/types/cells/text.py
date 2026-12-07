"""Words in a cell, with the role that sets how they look (= `text = "…"`, `role`, `tone`, `align`).

空の文章 (`text = ""`) のマスは高さを取らず、何も描かない (= 矢印が横切れる空き)。`role = "mono"` はコード・
コマンド・数式の行を等幅で、折らずに薄い地の枠に置く (= 枠は中が空でも見えるので、空きに数えない)。
"""

from __future__ import annotations

from types import MappingProxyType

from ...geometry import Rect
from ...parts.page import CARD_ALIGNS, Page
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec, read_tone
from ..core.registry import PageTypeError

#: 文章の役 (= `role`)。書かなければ本文の色と大きさ。`display` = 頁の主役の数字を特大で、`statement` = 頁の主役の
#: 1 文を大きな太字で、`label` = 列や行の見出しを太字で、`note` = 添える小さい字を灰で、`mono` = コード・コマンド・
#: 数式の行を等幅で、折らずに薄い地の枠に
ROLES = ("display", "statement", "label", "note", "mono")
#: 文章が読むキーのうち、字の見え方 (= 色の役と寄せ。`mono` は枠の中に等幅で置くので読まない)
TEXT_LOOKS = ("tone", "align")


class Text(Part):
    """Words the height they wrap to, at the top of their cell unless `valign` says otherwise."""

    name = "text"
    keys = MappingProxyType({"role": "belongs to a text", **{key: "belongs to a text of words" for key in TEXT_LOOKS}})
    traits = PartTraits(keeps_height=True, stops_short=True, narrows=True)

    def read(self, spec: Spec, cell: dict, what: str) -> dict:
        if "role" in cell and cell["role"] not in ROLES:
            raise PageTypeError(f"`role` is one of {', '.join(ROLES)}, not {cell['role']!r}")
        for key in TEXT_LOOKS:
            if key in cell and cell.get("role") == "mono":
                raise PageTypeError(f"`{key}` belongs to a text of words, and this cell holds "
                                    "a mono text (= code is set in its own box)")
        if "align" in cell and cell["align"] not in CARD_ALIGNS:
            raise PageTypeError(
                f"`align` is {' or '.join(repr(name) for name in CARD_ALIGNS)}, not {cell['align']!r}")
        return cell

    def measure(self, page: Page, spec: Spec, read: dict, width: int, what: str) -> int | None:
        if read.get("role") == "mono":
            return page.code_height(width, str(read["text"]))
        if self.blank(read):
            return 0                              # 空のマスは字の 1 行ぶんも取らない
        size, bold = page.text_face(read.get("role"))
        return page.theme.wrapped_height(str(read["text"]), max(width - 2 * page.theme.spacing.text_inset, 1), size,
                                         bold=bold)

    def draw(self, page: Page, spec: Spec, read: dict, rect: Rect, what: str, room: Room) -> Rect | None:
        if read.get("role") == "mono":
            page.code(room.stood, str(read["text"]))
            return room.stood
        if self.blank(read):
            return None                           # 空のマスは何も描かない (= 高さも無い)
        tone = read_tone(spec, read, what, "box") if "tone" in read else None
        page.text(room.stood, str(read["text"]), role=read.get("role"), tone=tone, align=read.get("align", "left"))
        return room.stood

    def blank(self, read: dict) -> bool:
        return read.get("role") != "mono" and not str(read["text"]).strip()

    def own_ground(self, read: dict) -> bool:
        return read.get("role") == "mono"
