"""An outline in a cell: lines, each with its own bullet, indent, size, colour and weight (= `outline = [{ text = "…", … }, …]`).

目次の左の一覧のように、行ごとに印・字下げ・大きさ・色・太さが違う一覧。行は表で書き (= 字だけの行は文字列でもよい)、
書けるキーは `text` (= 要る)・`bullet` (= 行頭の印。書かなければ無し)・`indent` (= 字下げの段の数。1 段は `gap_l` と
`gap_m` の合計)・`size` (= `caption`・`body`・`stage`。書かなければ `body`)・`tone` (= 字の色の役か `ink`・`muted`。
書かなければ `ink`)・`bullet_tone` (= 印の色。書かなければ字の色)・`bold`・`above` (= この行の上の間。`row` は行と行の間、
`s`・`m`・`l` は使い方の `gap_s`・`gap_m`・`gap_l`。書かなければ `row`。最初の行は何も空けない)。

印は字とは別の箱に置く (= 印を字と同じ run に入れると、頁を複製して文言を差し替える時に印付きの文言を別に書くことに
なる)。印の幅は字下げの段ごとに一番広い物に揃い、同じ段の字の頭が揃う。行が多くて高さが足りなければ、箱は止まる
(= 縮めない)。

要素の種類の名前 (`outline_mark`・`outline_line`) は、書き出しが印の字を読む名前 (= `write/pptx/_words.py`)。
"""

from __future__ import annotations

from dataclasses import dataclass

from ...geometry import Rect
from ...parts.elements import Text
from ...parts.page import Page
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec, only_keys, read_tone
from ..core.registry import PageTypeError

#: 行が書けるキー
LINE_KEYS = {"text", "bullet", "indent", "size", "tone", "bullet_tone", "bold", "above"}
#: `size` に書ける名前 (= 使い方の字の大きさの役)
SIZES = ("caption", "body", "stage")
#: `above` に書ける名前 (= `row` は行と行の間、ほかは使い方の間)
ABOVES = ("row", "s", "m", "l")
#: 字の色に、色の役のほかに書ける名前 (= 本文の色と灰)
INKS = ("ink", "muted")
#: 字の枠が左右に自分で取る余白の数 (= 左と右、それに印の箱と字の箱の間の 1 つ)
INSETS = 3


@dataclass(frozen=True)
class Line:
    """One line of an outline as it was written, read: its words and how they look."""

    text: str
    bullet: str
    indent: int
    size: str
    tone: str
    bullet_tone: str
    bold: bool
    above: str


@dataclass(frozen=True)
class LaidLine:
    """A line in the room it is set: how far it is indented, how wide its bullet is, how tall it stands, the gap above it."""

    line: Line
    size: float
    indent: int
    bullet_width: int
    height: int
    before: int


class Outline(Part):
    """Lines set one under another at the top of their cell, the height they wrap to (= it stops when the cell is lower)."""

    name = "outline"
    traits = PartTraits(keeps_height=True, stops_short=True, narrows=True)

    def read(self, spec: Spec, cell: dict, what: str) -> list[Line]:
        written = cell["outline"]
        where = f"{what}, outline"
        if not isinstance(written, list) or not written:
            raise PageTypeError(f"{where} is a list of lines, as in outline = [{{ text = \"…\" }}], not {written!r}")
        return [_read_line(spec, item, f"{where}, line {number}") for number, item in enumerate(written, start=1)]

    def measure(self, page: Page, spec: Spec, read: list[Line], width: int, what: str) -> int | None:
        laid = _lay(page, read, width)
        return sum(each.height + each.before for each in laid)

    def overflow_hint(self, page: Page, spec: Spec, read: list[Line], width: int, what: str) -> str | None:
        """How many lines the outline holds, and which of them fold (= what to cut, without trying a number after a number)."""
        laid = _lay(page, read, width)
        first = sum(1 for each in laid if not each.line.indent)
        folded = [f"{each.line.text[:20]!r} takes {round(each.height / page.theme.line_height(each.size))} lines"
                  for each in laid if each.height > page.theme.line_height(each.size)]
        return (f"= it holds {len(laid)} lines ({first} at the first level and {len(laid) - first} under them)"
                + (f", and {len(folded)} of them fold: {'; '.join(folded)}" if folded else ", none of them folded"))

    def draw(self, page: Page, spec: Spec, read: list[Line], rect: Rect, what: str, room: Room) -> Rect | None:
        theme, s = page.theme, page.theme.spacing
        top = room.stood.top
        for each in _lay(page, read, room.stood.width):
            line = each.line
            top += each.before
            # 印は、字の箱の左の余白と同じだけ一覧の端から下げる (= 印の箱は余白なし。揃えないと印が列の外へ出る)
            left = room.stood.left + each.indent + s.text_inset
            if line.bullet:
                page.elements.append(Text("outline_mark", Rect(left, top, each.bullet_width, theme.line_height(each.size)),
                                          line.bullet, each.size, _colour(page, line.bullet_tone, each.size, line.bold)))
            left += each.bullet_width
            page.elements.append(Text("outline_line", Rect(left, top, room.stood.right - left, each.height), line.text,
                                      each.size, _colour(page, line.tone, each.size, line.bold), bold=line.bold))
            top += each.height
        return room.stood


def _read_line(spec: Spec, item, where: str) -> Line:
    """One line, checked: a string is a line of words alone; a table may write the keys of `LINE_KEYS`."""
    if isinstance(item, str):
        item = {"text": item}
    only_keys(item, LINE_KEYS, where)
    if not str(item.get("text", "")).strip():
        raise PageTypeError(f"{where} has no `text` — a line says something")
    indent = item.get("indent", 0)
    if isinstance(indent, bool) or not isinstance(indent, int) or indent < 0:
        raise PageTypeError(f"{where}: `indent` is the number of steps a line stands in, 0 or more, not {indent!r}")
    for key, names, unsaid in (("size", SIZES, "body"), ("above", ABOVES, "row")):
        if item.get(key, unsaid) not in names:
            raise PageTypeError(f"{where}: `{key}` is one of {', '.join(names)}, not {item[key]!r}")
    if not isinstance(item.get("bold", False), bool):
        raise PageTypeError(f"{where}: `bold` is true or false, not {item['bold']!r}")
    tone = read_tone(spec, item, where, "ink", also=INKS)
    bullet_tone = read_tone(spec, {"tone": item["bullet_tone"]}, f"{where}: bullet_tone", "ink", also=INKS) \
        if "bullet_tone" in item else tone
    return Line(str(item["text"]), str(item.get("bullet", "")), indent, item.get("size", "body"), tone, bullet_tone,
                bool(item.get("bold", False)), item.get("above", "row"))


def _colour(page: Page, tone: str, size: float, bold: bool) -> str:
    """The colour a line's words (or its bullet) take: the body's ink or the grey, or the colour its tone carries."""
    palette = page.theme.palette
    if tone == "ink":
        return palette.ink
    return palette.muted if tone == "muted" else page.tone_ink(tone, size, bold)


def _gap(page: Page, name: str) -> int:
    """The distance `above` names (= the gap between rows of a list, or one of the page's three gaps)."""
    s = page.theme.spacing
    return s.row_gap if name == "row" else getattr(s, f"gap_{name}")


def _lay(page: Page, lines: list[Line], width: int) -> list[LaidLine]:
    """Every line with its size, indent, bullet width, height at `width`, and the gap above it (= none above the first).

    印の幅は字下げの段ごとに一番広い物 (= 「(9)」と「(10)」の後の字の頭が揃う)。印の無い段は幅を取らない。
    """
    theme, s = page.theme, page.theme.spacing
    step = s.gap_l + s.gap_m
    sizes = [getattr(theme.type, line.size) for line in lines]
    widest: dict[int, int] = {}
    for line, size in zip(lines, sizes):
        if line.bullet:
            widest[line.indent] = max(widest.get(line.indent, 0), theme.width(f"{line.bullet} ", size))
    laid = []
    for number, (line, size) in enumerate(zip(lines, sizes)):
        bullet_width = widest.get(line.indent, 0)
        room = max(width - line.indent * step - bullet_width - INSETS * s.text_inset, 1)
        laid.append(LaidLine(line, size, line.indent * step, bullet_width,
                             theme.wrapped_height(line.text, room, size, bold=line.bold),
                             _gap(page, line.above) if number else 0))
    return laid
