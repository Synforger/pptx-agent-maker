"""Words in a cell, with the role that sets how they look (= `text = "…"`, `role`, `tone`, `align`).

空の文章 (`text = ""`) のマスは高さを取らず、何も描かない (= 矢印が横切れる空き)。`role = "mono"` はコード・
コマンド・数式の行を等幅で、折らずに薄い地の枠に置く (= 枠は中が空でも見えるので、空きに数えない)。

`role = "marker"` は段の間の向きの 1 字 (= 「→」「↓」): 折り返さず、マスの全高の枠の中央に、本文と同じ濃さの太字で
置く (= 要素の種類 `marker`)。高さは 1 行。`role = "reading"` は図や表の読み方の 1〜2 行: 頁の読み方 (`note`) と同じ
要素を、置いた所から段の並びの下端まで (= 使い方の `box_height = "middle"` の時だけ字の分) の枠に置く。
`role = "stage"` は段の見出し (= 流れ図の段の名前): 中央に太字で段の大きさ、折り返しの高さは枠の幅いっぱい、枠はマスの
全高 (= 要素の種類 `stage`)。`role = "remark"` は段の下に添える字: 本文の大きさの灰、枠はマスの全高 (= 要素の種類 `note`)。`role = "name"` は行の名前: 折り返さない
1 行で、段の大きさの太字を、マスの全高の枠の縦の中央に置く (= 要素の種類 `label`。下向きの流れ図の段の名。幅は格子の
`columns = ["content", 1]` が字の幅ちょうどに取る)。
どれも見え方が決まっているので、`tone`・`align` は書けない。

マスの `weight = "content"` の文章は、折り返さない行として置く (= 要素の種類 `label`。幅が字の幅ちょうどなので、折り返す
枠では 1 文字ずつ折れる)。幅は一番長い行の字の幅 (= `natural_width`)、高さは行数 × 1 行。色の役 (`tone`) は書けず、
読み方 (`reading`) には書けない。
"""

from __future__ import annotations

from types import MappingProxyType

from ...geometry import Rect
from ...parts.page import CARD_ALIGNS, Page
from ...tokens import MONO_FACE
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec, read_tone
from ..core.row_keys import CONTENT
from ..core.registry import PageTypeError

#: 文章の役 (= `role`)。書かなければ本文の色と大きさ。`display` = 頁の主役の数字を特大で、`statement` = 頁の主役の
#: 1 文を大きな太字で、`label` = 列や行の見出しを太字で、`note` = 添える小さい字を灰で、`mono` = コード・コマンド・
#: 数式の行を等幅で、折らずに薄い地の枠に、`marker` = 段の間の向きの 1 字を、`reading` = 図や表の読み方を
ROLES = ("display", "statement", "label", "note", "mono", "marker", "reading", "stage", "remark", "name")
#: 見え方が決まっていて、色の役 (`tone`) も寄せ (`align`) も書けない役 (= `mono` のほかに)。`marker` は中央に太字で、
#: `reading` は頁の読み方と同じ灰で置く
FIXED_ROLES = ("marker", "reading", "stage", "remark", "name")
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
            if key in cell and cell.get("role") in FIXED_ROLES:
                raise PageTypeError(f"`{key}` belongs to a text of words, and this cell holds "
                                    f"a {cell['role']} text (= it is set the one way a {cell['role']} is)")
        if cell.get("weight") == CONTENT:
            if "tone" in cell:
                raise PageTypeError(f"a text of `weight = \"{CONTENT}\"` is set on one line in the ink of the page — "
                                    "leave `tone` out")
            if cell.get("role") == "reading":
                raise PageTypeError(f"a reading takes the width of the row it stands in, not `weight = \"{CONTENT}\"`")
        if "align" in cell and cell["align"] not in CARD_ALIGNS:
            raise PageTypeError(
                f"`align` is {' or '.join(repr(name) for name in CARD_ALIGNS)}, not {cell['align']!r}")
        return cell

    def measure(self, page: Page, spec: Spec, read: dict, width: int, what: str) -> int | None:
        if read.get("role") == "mono":
            return page.code_height(width, str(read["text"]))
        if self.blank(read):
            return 0                              # 空のマスは字の 1 行ぶんも取らない
        if read.get("role") == "marker":
            return len(str(read["text"]).split("\n")) * page.theme.line_height(page.theme.type.marker)
        if read.get("role") == "reading":
            return page.theme.text_height(str(read["text"]), width)
        if read.get("role") == "name":
            return len(str(read["text"]).split("\n")) * page.theme.line_height(page.theme.type.stage)
        if read.get("role") == "stage":
            return page.theme.wrapped_height(str(read["text"]), width, page.theme.type.stage, bold=True)
        if read.get("role") == "remark":
            return page.theme.wrapped_height(str(read["text"]), max(width - 2 * page.theme.spacing.text_inset, 1),
                                             page.theme.type.body)
        size, bold = page.text_face(read.get("role"))
        if read.get("weight") == CONTENT:
            return len(str(read["text"]).split("\n")) * page.theme.line_height(size)
        return page.theme.wrapped_height(str(read["text"]), max(width - 2 * page.theme.spacing.text_inset, 1), size,
                                         bold=bold)

    def draw(self, page: Page, spec: Spec, read: dict, rect: Rect, what: str, room: Room) -> Rect | None:
        if read.get("role") == "mono":
            page.code(room.stood, str(read["text"]))
            return room.stood
        if self.blank(read):
            return None                           # 空のマスは何も描かない (= 高さも無い)
        if read.get("role") == "marker":
            page.marker(rect, str(read["text"]))
            return rect
        if read.get("role") == "reading":
            return self._reading(page, read, room)
        if read.get("role") == "name":
            page.label(rect, str(read["text"]), size=page.theme.type.stage, bold=True)
            return rect
        if read.get("role") == "stage":
            page.stage(rect, str(read["text"]))
            return rect
        if read.get("role") == "remark":
            page.note(rect, str(read["text"]))
            return rect
        if read.get("weight") == CONTENT:
            role, align = read.get("role"), read.get("align", "left")
            size, bold = page.text_face(role)
            page.label(room.stood, str(read["text"]), align=align, size=size, bold=bold)
            return room.stood
        tone = read_tone(spec, read, what, "box") if "tone" in read else None
        page.text(room.stood, str(read["text"]), role=read.get("role"), tone=tone, align=read.get("align", "left"))
        return room.stood

    def natural_width(self, page: Page, spec: Spec, read: dict, what: str) -> int | None:
        theme, s = page.theme, page.theme.spacing
        lines = str(read["text"]).split("\n")
        role = read.get("role")
        if role == "mono":
            wide = max(theme.width(line, theme.type.body, family=MONO_FACE) for line in lines) + 2 * (s.pad + s.text_inset)
        else:
            size, bold = (theme.type.marker, True) if role == "marker" else page.text_face(role)
            wide = max(theme.width(line, size, bold=bold) for line in lines)
        return 0 if self.blank(read) else wide

    def blank(self, read: dict) -> bool:
        return read.get("role") != "mono" and not str(read["text"]).strip()

    def own_ground(self, read: dict) -> bool:
        return read.get("role") == "mono"

    @staticmethod
    def _reading(page: Page, read: dict, room: Room) -> Rect:
        """How to read what is above, from where it stands to the foot of the rows it is in (= its words' height when the deck sets the body in the middle)."""
        stood = room.stood
        words = page.theme.text_height(str(read["text"]), stood.width)
        reach = words if page.theme.box_height == "middle" else max(room.floor - stood.top, words)
        frame = Rect(stood.left, stood.top, stood.width, reach)
        page.note(frame, str(read["text"]))
        return frame
