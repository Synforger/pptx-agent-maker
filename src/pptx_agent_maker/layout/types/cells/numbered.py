"""A card with a numbered disc in a cell: `numbered = { number = 2, name = "…", summary = "…", marked = …, tone = … }`.

角丸の地に、左の塗りの丸 (= 番号) と、右の名前 (= 太字) とその下の要旨 (= 細字) を置く。目次の章のカード。丸は名前と
要旨の高さの中央に置き、カードは置かれたマスを使い切る (= 同じ段に `weight` を書いたカードを並べれば、列の高さを等分する)。

`marked = true` は今の物 (= 差し色のごく薄い地に、差し色の丸と紙の色の数字、差し色の題)。書かなければ灰 (= 灰の丸に本文の
色の数字、灰の地、灰の題。灰の丸の上の白や灰の数字は読めない)。`tone` は `marked` の物の色の役 (= 色を運ぶ役は同じ形を
その色で、薄い地の役は地そのものをカードの地にして、丸はその地を濃くした色、題は本文の色にする)。数字の色は丸の色で
読める方。枠は引かない。

要素の種類の名前 (`numbered_card` ほか) は、書き出しが数字を丸の中央に置く名前 (= `write/pptx/_words.py`)。
"""

from __future__ import annotations

from ...geometry import Rect
from ...parts.elements import Ellipse, Fill, Text
from ...parts.page import Page
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec, only_keys, read_tone
from ..core.registry import PageTypeError

#: 番号のカードが書けるキー
NUMBERED_KEYS = {"number", "name", "summary", "marked", "tone"}


class Numbered(Part):
    """One card holding a disc with its number, a name and a line under it, as tall as its words and the disc need."""

    name = "numbered"
    traits = PartTraits(stops_short=True, narrows=True)

    def read(self, spec: Spec, cell: dict, what: str) -> dict:
        where = f"{what}, numbered"
        card = cell["numbered"]
        only_keys(card, NUMBERED_KEYS, where)
        number = card.get("number")
        if isinstance(number, bool) or not isinstance(number, (int, str)) or not str(number).strip():
            raise PageTypeError(f"{where}: `number` is the number in the disc (= a whole number, or a short word), "
                                f"not {number!r}")
        if not str(card.get("name", "")).strip():
            raise PageTypeError(f"{where} has no `name` — a card says what it is")
        if not isinstance(card.get("marked", False), bool):
            raise PageTypeError(f"{where}: `marked` is true or false, not {card['marked']!r}")
        tone = ""
        if "tone" in card:
            if not card.get("marked"):
                raise PageTypeError(f"{where}: `tone` is the colour of the card `marked` names, and this card is not marked")
            tone = read_tone(spec, card, where, "box")
        return {**card, "tone": tone}

    def measure(self, page: Page, spec: Spec, read: dict, width: int, what: str) -> int | None:
        return _needed(page, read, width)

    def draw(self, page: Page, spec: Spec, read: dict, rect: Rect, what: str, room: Room) -> Rect | None:
        theme, s, t, p = page.theme, page.theme.spacing, page.theme.type, page.theme.palette
        marked = bool(read.get("marked"))
        card, disc_colour, number_colour, name_colour = _colours(page, read["tone"]) if marked else (
            p.wash, p.rule, p.ink, p.muted)
        disc = _disc(page)
        circle = Rect(rect.left + s.gap_m, rect.top + (rect.height - disc) // 2, disc, disc)
        words = _words(page, rect, circle)
        width = max(words.width - 2 * s.text_inset, 1)
        named, said = _stands(page, read, width)
        page.elements.append(Fill("numbered_card", rect, card, rounded=True))
        page.elements.append(Ellipse("numbered_disc", circle, disc_colour))
        page.elements.append(Text("numbered_number", circle, str(read["number"]), t.heading, number_colour, bold=True,
                                  align="center"))
        top = words.top + (words.height - named - said) // 2
        page.elements.append(Text("numbered_name", Rect(words.left, top, words.width, named), str(read["name"]),
                                  t.stage, name_colour, bold=True))
        if read.get("summary"):
            page.elements.append(Text("numbered_summary", Rect(words.left, top + named, words.width, said),
                                      str(read["summary"]), t.body, name_colour))
        return rect


def _disc(page: Page) -> int:
    """The side of the disc: two lines of a heading (= the size of the discs of the decks that had this card)."""
    return 2 * page.theme.line_height(page.theme.type.heading)


def _words(page: Page, rect: Rect, circle: Rect) -> Rect:
    """Where the name and the line under it stand: right of the disc, inside the card's pad."""
    s = page.theme.spacing
    return Rect(circle.right + s.gap_m, rect.top + s.pad, max(rect.right - s.pad - circle.right - s.gap_m, 1),
                max(rect.height - 2 * s.pad, 1))


def _stands(page: Page, read: dict, width: int) -> tuple[int, int]:
    """(the height of the name, the height of the line under it; none without one) at a words' width `width`."""
    theme, t = page.theme, page.theme.type
    named = theme.wrapped_height(str(read["name"]), width, t.stage, bold=True)
    said = theme.wrapped_height(str(read["summary"]), width, t.body) if read.get("summary") else 0
    return named, said


def _needed(page: Page, read: dict, width: int) -> int:
    """The height a card `width` wide needs: its words or its disc, whichever is taller, and the pad over and under."""
    s = page.theme.spacing
    disc = _disc(page)
    room = Rect(0, 0, width, 1)
    words = _words(page, room, Rect(s.gap_m, 0, disc, disc))
    named, said = _stands(page, read, max(words.width - 2 * s.text_inset, 1))
    return max(named + said, disc) + 2 * s.pad


def _colours(page: Page, tone: str) -> tuple[str, str, str, str]:
    """(the card's ground, the disc, the number in it, the name) of a marked card.

    色の役を書かなければ差し色 (= 差し色のごく薄い地、差し色の丸に紙の色の数字、差し色の題)。書けば、色を運ぶ役
    (= `Page.carries_colour`) は同じ形をその色で、薄い地の役は地そのものをカードの地にして、丸はその地を濃くした色
    (= `Palette.edge`)、題は本文の色にする。数字の色は丸の色で読める方 (= `words_on`)。
    """
    t, p = page.theme.type, page.theme.palette
    if not tone:
        return p.thinned(p.FAINT), p.accent, p.paper, p.accent
    fill = page.ground(tone, t.heading, True)[0]
    if page.carries_colour(tone, t.heading, True):
        card, disc, name = p.thinned(p.FAINT, fill), fill, page.tone_ink(tone, t.stage, True)
    else:
        card, disc, name = fill, p.edge(fill), p.ink
    return card, disc, p.words_on(disc, t.heading, True), name
