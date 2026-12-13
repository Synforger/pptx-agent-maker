"""What the preview asks of whatever turns decks into PDFs, so that how soffice is run can be swapped.

`Spawned` and `Resident` are the two it has; `choice` picks one when the preview starts.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol


class Converter(Protocol):
    """Turns prepared decks into PDFs."""

    def convert(self, decks: Sequence[Path], work_dir: Path, profile: Path) -> list[Path]:
        """Convert `decks`; their PDFs, named after the decks and standing in `work_dir`, in the order given.

        `profile` is a user profile of LibreOffice that the caller holds for this conversion. Raises `RenderError`
        when a deck cannot be converted, or the conversion passes its deadline.
        """
