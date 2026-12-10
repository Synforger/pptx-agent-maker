"""Open a deck in PowerPoint on the machine the preview's server runs on, when that is a Mac.

`server` calls this. It is the one place that runs the command that opens a deck.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

APP_NAME = "Microsoft PowerPoint"
APP_PATH = Path("/Applications") / f"{APP_NAME}.app"
# `open` returns once macOS has taken the request, without waiting for the deck to load.
OPEN_TIMEOUT_S = 30


def can_open() -> bool:
    """Whether a deck can be opened here: this is macOS and PowerPoint is in /Applications."""
    return sys.platform == "darwin" and APP_PATH.exists()


def open_deck(pptx: Path) -> None:
    """Open `pptx` in PowerPoint. Raises `OSError`, saying why, when it could not be opened."""
    # An absolute path never reads as an option of the command.
    command = ["open", "-a", APP_NAME, str(pptx.absolute())]
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors="replace",
                              timeout=OPEN_TIMEOUT_S, check=False)
    except subprocess.TimeoutExpired as error:
        raise OSError(f"PowerPoint did not open within {OPEN_TIMEOUT_S} seconds") from error
    if done.returncode != 0:
        said = done.stderr.strip() or f"`open` ended with code {done.returncode}"
        raise OSError(f"PowerPoint could not open the deck: {said}")
