"""Open a deck in PowerPoint on the machine the preview's server runs on, when that is a Mac.

`server` calls this. It is the one place that runs the command that opens a deck.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

APP_NAME = "Microsoft PowerPoint"
APP_PATH = Path("/Applications") / f"{APP_NAME}.app"
# The deck is handed over by AppleScript, not by `open -a`: PowerPoint took no deck from `open -a` on the Mac it was
# tried on (the command ended with 0 and PowerPoint held no presentation), and opened the same deck when asked by
# AppleScript. The path goes in as the script's argument, so no text of it is read as AppleScript.
# The first time the preview's process asks, macOS asks the person at the Mac to let it control PowerPoint.
SCRIPT = ("on run argv", f'tell application "{APP_NAME}"', "activate", "open POSIX file (item 1 of argv)",
          "end tell", "end run")
# AppleScript returns once PowerPoint has taken the deck; a question on the screen can hold it, so it is cut off.
OPEN_TIMEOUT_S = 30
# What macOS answers while the person at the Mac has not let the preview control PowerPoint
NOT_ALLOWED = "-1743"


def can_open() -> bool:
    """Whether a deck can be opened here: this is macOS and PowerPoint is in /Applications."""
    return sys.platform == "darwin" and APP_PATH.exists()


def open_deck(pptx: Path) -> None:
    """Open `pptx` in PowerPoint. Raises `OSError`, saying why, when it could not be opened."""
    command = ["osascript", *(part for line in SCRIPT for part in ("-e", line)), str(pptx.absolute())]
    try:
        done = subprocess.run(command, capture_output=True, text=True, errors="replace",
                              timeout=OPEN_TIMEOUT_S, check=False)
    except subprocess.TimeoutExpired as error:
        raise OSError(f"PowerPoint did not open within {OPEN_TIMEOUT_S} seconds") from error
    if done.returncode != 0:
        said = done.stderr.strip() or f"`osascript` ended with code {done.returncode}"
        if NOT_ALLOWED in said:
            said = ("macOS has not let the preview control PowerPoint yet — allow it once in System Settings > "
                    "Privacy & Security > Automation")
        raise OSError(f"PowerPoint could not open the deck: {said}")
