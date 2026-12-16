"""The conversion that starts one soffice for each conversion and lets it end with the conversion."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from pptx_live_preview.render import convert_to_pdfs


class Spawned:
    """One soffice process for each conversion, on the profile it is lent (= `render.convert_to_pdfs`).

    It works on every machine soffice runs on, and pays soffice's start-up on every conversion.

    ⚠ On macOS each conversion shows a LibreOffice icon on the Dock and in the app switcher until it ends (= LibreOffice
    tdf#113601: a headless soffice is still an application), and a soffice of its own cannot be told to hide it. That
    is why it is the fallback: `Resident` turns its one soffice into a process with no icon.
    """

    def convert(self, decks: Sequence[Path], work_dir: Path, profile: Path) -> list[Path]:
        return convert_to_pdfs(list(decks), work_dir, profile)
