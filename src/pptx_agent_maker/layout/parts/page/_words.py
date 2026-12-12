"""The words of a page: text, code, notes, points, voices, captions (= the `Page` methods that set text).

`Page` が継ぐ。
"""

from __future__ import annotations

from ...geometry import Rect
from ...tokens import MONO_FACE
from ..elements import Bar, Fill, Text
from ._kinds import Voice, VOICE_WIDTH, PageFullError


class _Words:
    """The things made of words: text, code, notes, points, voices and captions."""

    def text_face(self, role: str | None = None) -> tuple[float, bool]:
        """(size, bold) of the words of a `text` in this role (= the side that counts its height and the side that sets it read one).

        書かなければ本文 (= 本文の大きさ、太字でない)。`label` は列や行の見出し (= `stage` の大きさの太字)、`note` は
        添える小さい字 (= `caption` の大きさ)、`display` は頁の主役の数字 (= `Type.display` の太字)、`statement` は
        頁の主役の 1 文 (= `Type.statement` の太字)。
        """
        t = self.theme.type
        return {"display": (t.display, True), "statement": (t.statement, True), "label": (t.stage, True),
                "note": (t.caption, False), "stage": (t.stage, True), "name": (t.stage, True)}.get(role, (t.body, False))

    def text(self, rect: Rect, text: str, *, role: str | None = None, tone: str | None = None,
             align: str = "left") -> None:
        """Words that are part of what the page says: the body's colour, at the body's size.

        `role` は字の大きさと太さ (= `text_face`)。色は、書かなければ役ごと (= 本文と見出しと `statement` は本文の色、
        `note` は灰、`display` は差し色)。`tone` を書けばその色の役の字 (= `tone_ink`)。
        """
        p = self.theme.palette
        size, bold = self.text_face(role)
        colour = self.tone_ink(tone, size, bold) if tone else {"note": p.muted, "display": p.accent}.get(role, p.ink)
        self.elements.append(Text("display" if role == "display" else "text", rect, text, size, colour,
                                  bold=bold, align=align))

    def display(self, rect: Rect, text: str, *, tone: str | None = None, align: str = "left") -> None:
        """The figure the page is about, set very large (= `Type.display`): bold, in the accent."""
        self.text(rect, text, role="display", tone=tone, align=align)

    def code_height(self, width: int, text: str) -> int:
        """How tall a block of code stands: its lines as written, with the room of a box round them.

        ⚠ **折らない。**コードとコマンドは、行の途中で折ると別の意味になる (= 字下げも桁も崩れる)。
        いちばん長い行が枠に入らなければ止まる (= 行を短くするか、マスを広げる)。
        """
        s, t = self.theme.spacing, self.theme.type
        lines = str(text).split("\n")
        widest = max(self.theme.width(line, t.body, family=MONO_FACE) for line in lines)
        room = width - 2 * (s.pad + s.text_inset)
        if widest > room:
            raise PageFullError(
                f"a line of code runs {widest} EMU and the box holds {room} — lines of code are not "
                "broken; shorten the line, or give the cell more width")
        return len(lines) * self.theme.line_height(t.body) + 2 * s.pad

    def code(self, rect: Rect, text: str) -> None:
        """Lines of code, a command or an equation: monospaced, as written, on a light ground with its edge."""
        s, t = self.theme.spacing, self.theme.type
        fill, ink, edge = self.ground("band")
        self.elements.append(Fill("code_box", rect, fill, edge))
        self.elements.append(Text("code", rect.inset(left=s.pad, right=s.pad, top=s.pad, bottom=s.pad),
                                  str(text), t.body, ink, family=MONO_FACE))

    def note(self, rect: Rect, text: str) -> None:
        """One or two lines telling the reader how to read what is above."""
        t, p = self.theme.type, self.theme.palette
        self.elements.append(Text("note", rect, text, t.body, p.muted))

    def points(self, rect: Rect, items: list[str]) -> None:
        """The readings this page hands over, one per line.

        `note` (= 図表の読み方) とは別物なので分けてある ― こちらは頁の中身そのもので、
        行が増えれば頁が持てる量を超える。空の行は落とす (= 文字の無い run を書かない)。
        """
        t, p = self.theme.type, self.theme.palette
        lines = self._point_lines(items)
        if not lines:
            raise ValueError(
                "points was given nothing to say — drop the block rather than "
                "leaving an empty one"
            )
        self.elements.append(Text("points", rect, "\n".join(lines), t.body, p.ink))

    @staticmethod
    def _point_lines(items: list[str]) -> list[str]:
        """The lines `points` writes: a dash before each, its leading spaces kept, blank ones dropped."""
        # 先頭の空白は階層なので残す (= 落とすと章と小項目が同じ並びに潰れる)
        return [f"{' ' * (len(str(item)) - len(str(item).lstrip()))}\u2014 {str(item).strip()}"
                for item in items if str(item).strip()]

    def _voice_rows(self, width: int, voices: list["Voice"]) -> tuple[int, list[list["Voice"]]]:
        """(how many stand side by side, the voices row by row) at this width."""
        gap = self.theme.spacing.gap_m
        most = max(1, min(len(voices), (width + gap) // (VOICE_WIDTH + gap)))
        # 行の数は幅で決まる数のまま、1 行に並ぶ数を均す (= 6 つを 5 つと 1 つにせず、3 つずつ)
        across = -(-len(voices) // -(-len(voices) // most))
        return across, [voices[start:start + across] for start in range(0, len(voices), across)]

    def _voice_heights(self, width: int, voices: list["Voice"]) -> tuple[int, list[tuple[int, int]]]:
        """(how many across, and for every row: the height of its bubbles and of the whole row)."""
        t, s = self.theme.type, self.theme.spacing
        across, rows = self._voice_rows(width, voices)
        room = max((width - s.gap_m * (across - 1)) // across - 2 * s.pad, 1)
        heights = []
        for row in rows:
            bubble = max(self.theme.wrapped_height(voice.text, room) for voice in row) + 2 * s.pad
            who = self.theme.line_height(t.caption) if any(voice.who for voice in row) else 0
            heights.append((bubble, bubble + s.gap_m + who))
        return across, heights

    def voices_height(self, width: int, voices: list["Voice"]) -> int:
        """How tall `voices` stands at this width (= every row, and the gaps between them)."""
        _across, heights = self._voice_heights(width, voices)
        return sum(whole for _bubble, whole in heights) + self.theme.spacing.gap_m * (len(heights) - 1)

    def voices(self, rect: Rect, voices: list["Voice"]) -> None:
        """What people said, each in a speech bubble with who said it under its tail.

        ⚠ **吹き出しは 1 つの図形** (= 尾の付いた角丸の矩形。PowerPoint の「角丸四角形吹き出し」)。字は
        その中に持たせ、人が動かしても尾と字が離れない。尾は左下へ、誰の声かはその尾の先の下に小さく。
        1 行に並ぶ数はマスの幅で決まり (= `VOICE_WIDTH`)、行どうしで数を均す。同じ行の吹き出しは一番高い
        ものに揃う。

        ⚠ **見出しは持たない。**カードで声を置いていた間は、短い声 1 つにも見出しの行が付いて箱が高くなり、
        数の札と同じ見た目で「声」だと目に入らなかった。
        """
        if not voices:
            raise ValueError("voices was given no one's words — drop the cell rather than leaving it empty")
        t, s, p = self.theme.type, self.theme.spacing, self.theme.palette
        needed = self.voices_height(rect.width, voices)
        if needed > rect.height:
            raise PageFullError(f"the voices need {needed} EMU of height and have {rect.height} — "
                                "fewer or shorter voices, or a cell of their own")
        across, heights = self._voice_heights(rect.width, voices)
        _across, rows = self._voice_rows(rect.width, voices)
        top = rect.top
        for row, (bubble, whole) in zip(rows, heights):
            for cell, voice in zip(Rect(rect.left, top, rect.width, whole).columns(across, s.gap_m), row):
                look = self.look(voice.style, t.body)
                self.elements.append(Bar("voice", Rect(cell.left, cell.top, cell.width, bubble), voice.text,
                                         t.body, look.ink, fill=look.fill, outline=look.outline,
                                         align="left", shape="voice"))
                if voice.who:
                    self.elements.append(Text(
                        "voice_who", Rect(cell.left + s.pad, cell.top + bubble + s.gap_m,
                                          cell.width - s.pad, self.theme.line_height(t.caption)),
                        voice.who, t.caption, p.muted))
            top += whole + s.gap_m

    def points_height(self, width: int, items: list[str]) -> int:
        """How tall `points` stands at this width, counted on the lines it writes."""
        room = max(width - 2 * self.theme.spacing.text_inset, 1)
        return sum(self.theme.wrapped_height(line, room) for line in self._point_lines(items))

    def caption(self, rect: Rect, text: str, *, align: str = "center") -> None:
        """A label under something the type has already placed."""
        t, p = self.theme.type, self.theme.palette
        self.elements.append(Text("caption", rect, text, t.caption, p.muted, align=align))
