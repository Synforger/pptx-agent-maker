"""Which decks of a list are versions of one deck: the key that they share, and the tier it was decided at.

Called by the server for each deck it lists. The editor the preview was started with knows the project (it says
which round a deck came from, or which manifest wrote it); a deck it knows nothing of is told by its own cover title
and the names of its first-level chapters.
"""

from __future__ import annotations

import json
from pathlib import Path

from .editor import Editor
from .outline import Outline

OUTLINE_KEY = "outline:"


def series_of(pptx: Path, outline: Outline, editor: Editor | None) -> str | None:
    """The key the versions of this deck share, or None when nothing tells it from any other deck.

    The editor's key comes first; a deck it does not know has the key of its own cover and chapters.
    """
    # A toolkit older than this preview hands in an editor that has no `series`
    ask = getattr(editor, "series", None)
    if ask is not None:
        try:
            known = ask(pptx)
        except (OSError, ValueError):  # the project cannot be read now; the deck's own outline still tells
            known = None
        if known:
            return known
    return _from_outline(outline)


def _from_outline(outline: Outline) -> str | None:
    """The cover's title with the names of the first-level chapters, in order (= None for a deck with neither)."""
    cover = outline.titles[0].strip() if outline.titles else ""
    chapters = [node["name"] for node in outline.tree if "name" in node]
    if not cover and not chapters:
        return None
    return OUTLINE_KEY + json.dumps([cover, chapters], ensure_ascii=False)
