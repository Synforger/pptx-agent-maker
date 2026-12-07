"""What people said, in a cell: each `{ text = "…", who = "…", tone = "…" }` (= `who` and `tone` may be left out)."""

from __future__ import annotations

from ...geometry import Rect
from ...parts.look import Style
from ...parts.page import Page, Voice
from ..core.part import Part, PartTraits, Room
from ..core.read import Spec, only_keys, read_tone
from ..core.registry import PageTypeError

#: 声 1 つが読むキー
VOICE_KEYS = ("text", "who", "tone")


class Voices(Part):
    """The words people said and who said them, the height they wrap to."""

    name = "voices"
    traits = PartTraits(keeps_height=True, stops_short=True, narrows=True)

    def read(self, spec: Spec, cell: dict, what: str) -> list[Voice]:
        listed = cell["voices"]
        if not isinstance(listed, list) or not listed:
            raise PageTypeError("`voices` is a list of { text = …, who = … }, at least one")
        found = []
        for number, item in enumerate(listed, start=1):
            where = f"voice {number}"
            if not isinstance(item, dict):
                raise PageTypeError(f"{where} is {item!r} — write it as {{ text = \"…\", who = \"…\" }}")
            only_keys(item, set(VOICE_KEYS), where)
            text = str(item.get("text", "")).strip()
            if not text:
                raise PageTypeError(f"{where} has no `text` — a voice is what someone said")
            found.append(Voice(text, str(item.get("who", "")).strip(),
                               Style(read_tone(spec, item, where, "box") if "tone" in item else "box")))
        return found

    def measure(self, page: Page, spec: Spec, read: list[Voice], width: int, what: str) -> int | None:
        return page.voices_height(width, read)

    def draw(self, page: Page, spec: Spec, read: list[Voice], rect: Rect, what: str, room: Room) -> Rect | None:
        page.voices(room.stood, read)
        return room.stood
