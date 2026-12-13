"""A picture in a cell, with its caption, the names beside it (`marks`) or rules across it (`guides`).

絵は横幅いっぱいで、`valign` を書かなければ上に寄る (= 同じ段の表や文章と上端が揃う)。縦が足りなければ縮む。
`inset` (= cm) は絵の左右に取る内側の余白で、隣のマスとの間は変えずに絵だけを細くする。
"""

from __future__ import annotations

from numbers import Real
from types import MappingProxyType

from ...geometry import Rect, cm
from ...parts.page import Page, PageFullError
from ..bodies import arrange
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec, read_tone
from ..core.registry import PageTypeError
from ..core.rows import standing


class Figure(Part):
    """One picture, as wide as its cell (= less its `inset`), as tall as its shape asks up to the cell's height."""

    name = "figure"
    keys = MappingProxyType({
        "caption": "belongs to a figure",
        "marks": "belong to a figure",
        "mark_tone": "belongs to a figure",
        "guides": "belongs to a figure",
        "guide_tone": "belongs to a figure",
        "inset": "belongs to a figure",
    })
    traits = PartTraits(keeps_height=True, called_bare="figure with its words")

    def read(self, spec: Spec, cell: dict, what: str) -> dict:
        if "inset" in cell:
            inset = cell["inset"]
            if isinstance(inset, bool) or not isinstance(inset, Real) or inset < 0:
                raise PageTypeError(f"`inset` is the room left and right of the picture in cm, "
                                    f"0 or more, not {inset!r}")
        for key in ("valign", "inset"):
            if key in cell and "marks" in cell:
                raise PageTypeError(f"a figure with `marks` stands where its names put it — "
                                    f"`{key}` is for a figure without them")
        if "guides" in cell and "marks" in cell:
            raise PageTypeError("a figure carries `marks` or `guides`, not both — the names beside the picture "
                                "and the rules across it are two ways to read the same height")
        _guides(spec, cell, what)                 # 線の書き方の誤りは、置く前の測りで止める
        _tone_of(spec, cell, "marks", "the points `marks` draw", what)   # 点の色の誤りも同じ
        return cell

    def fit(self, page: Page, spec: Spec, read: dict, width: int, what: str) -> int | None:
        # 名の付いた点の絵は、置く側 (= `marked_figure`) が名の分の幅を取るので、幅から高さが決まらない
        if "marks" in read:
            return None
        _source, aspect = Spec({"figure": read["figure"]}, spec.asset, spec.aspect, spec.theme).figure()
        return _wanted(page, max(width - 2 * cm(read.get("inset", 0)), 1), aspect, str(read.get("caption", "")))

    def floor(self, page: Page, spec: Spec, read: dict, width: int, what: str) -> int | None:
        wanted = self.fit(page, spec, read, width, what)
        if wanted is None:
            return None
        caption = str(read.get("caption", ""))
        words = page.theme.spacing.gap_s + page.theme.caption_height(caption, width) if caption else 0
        # 幅いっぱいでも `figure_floor` に届かない横長の絵は、詰められたのではないので、自分の高さが下限
        return min(wanted, page.theme.spacing.figure_floor + words)

    def draw(self, page: Page, spec: Spec, read: dict, rect: Rect, what: str, room: Room) -> Rect | None:
        source, aspect = Spec({"figure": read["figure"]}, spec.asset, spec.aspect, spec.theme).figure()
        caption = str(read.get("caption", ""))
        if "marks" in read:
            arrange.marked_figure(page, rect, source, aspect, arrange.read_marks(read["marks"], what),
                                  caption, what, tone=_tone_of(spec, read, "marks", "the points `marks` draw", what))
            return None
        inset = cm(read.get("inset", 0))
        if 2 * inset >= rect.width:
            raise PageFullError(f"`inset` leaves {inset} EMU on each side of a cell {rect.width} EMU "
                                "wide, and no room for the picture — a smaller `inset`, or a wider cell")
        frame = rect.inset(x=inset)
        block = min(_wanted(page, frame.width, aspect, caption), frame.height)
        stood = standing(frame, block, read.get("valign", "top"))
        words = page.theme.spacing.gap_s + page.theme.caption_height(caption, frame.width) if caption else 0
        # 絵の枠は、絵が立つ所でなく、マスいっぱい (= 名の行を除く。絵を作る人が縦横比を合わせる枠)
        placed = page.figure(stood, source, aspect, caption=caption,
                             frame=Rect(frame.left, frame.top, frame.width, max(frame.height - words, 0)))
        shares, tone = _guides(spec, read, what)
        for share in shares:
            y = placed.top + round(share * placed.height)
            page.line((placed.left, y), (placed.right, y), tone=tone)
        return stood

    def own_ground(self, read: dict) -> bool:
        # 名や印の付いた絵は、字を持つので濃い地の上では読めない
        return not ("caption" in read or "marks" in read)


def _wanted(page: Page, width: int, aspect: float, caption: str) -> int:
    """How tall a picture `width` wide stands with its caption under it (= the picture's own height from its shape)."""
    return round(width / aspect) + (page.theme.spacing.gap_s + page.theme.caption_height(caption, width) if caption else 0)


def _guides(spec: Spec, cell: dict, what: str) -> tuple[tuple[float, ...], str]:
    """The heights a figure is ruled at (= shares of the picture's height, from its top) and the tone of the rules.

    線の色の役は `guide_tone` (= 書かなければ `accent`。読むのは `_tone_of`)。色の決まりは `Page.tone_ink` が読む。
    """
    tone = _tone_of(spec, cell, "guides", "the rules `guides` draws", what)
    if "guides" not in cell:
        return (), ""
    listed = cell["guides"]
    if not isinstance(listed, list) or not listed:
        raise PageTypeError("`guides` is a list of numbers between 0 and 1 (= how far down the picture "
                            "each rule falls), as in [0.25, 0.5, 0.75]")
    for value in listed:
        if isinstance(value, bool) or not isinstance(value, Real) or not 0 < value < 1:
            raise PageTypeError(f"`guides` holds {value!r} — a rule falls at a share of the picture's "
                                "height, a number above 0 and below 1")
    return tuple(float(value) for value in listed), tone


def _tone_of(spec: Spec, cell: dict, part: str, drawn: str, what: str) -> str:
    """The tone of what a figure's `part` draws on it (= `<part>_tone`, else `accent`), refused when there is no `part`.

    絵の上に描く物 (= `guides` の線、`marks` の点) の色の役は、どれも `<部品の鍵>_tone` で、カードの `tone` と
    同じ名前を読む。部品の無いマスに色だけ書けば止める (= 何も描かないのに色を書いたのは、書き違えか消し忘れ)。
    """
    key = f"{part[:-1]}_tone"
    if key in cell and part not in cell:
        raise PageTypeError(f"`{key}` is the colour of {drawn}, and this cell has none")
    return read_tone(spec, {"tone": cell.get(key, "accent")}, f"{what}: `{key}`", "accent")
