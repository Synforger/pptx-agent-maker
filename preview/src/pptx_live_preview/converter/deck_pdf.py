"""The preview's way to a deck's PDF: prepare the deck, and hand it to the converter chosen when the preview started."""

from __future__ import annotations

import os
from pathlib import Path

from pptx_live_preview.converter.choice import chosen
from pptx_live_preview.render import prepare_deck

#: Chosen once, when the preview starts, from its environment.
CONVERTER = chosen(os.environ)


def to_pdf(pptx: Path, work_dir: Path, profile: Path) -> Path:
    """Convert `pptx` to a PDF inside `work_dir`; `profile` is the user profile the caller holds for it."""
    return CONVERTER.convert([prepare_deck(pptx, work_dir)], work_dir, profile)[0]
