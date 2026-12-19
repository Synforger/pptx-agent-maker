"""Which decks are versions of one deck: what `round` and `build` record, and the key that says so.

`round` writes "this round came from that one"; `build` writes "this manifest wrote that file". Both go to one
file in the tool's state folder. `key_of` reads them and gives the decks of one chain of rounds, or of one
manifest that wrote under several names, the same key. The live preview asks for it through its editor, so a
window that looks at the newest version follows the next one.
"""

from __future__ import annotations

import json
import os
import tempfile
import unicodedata
from pathlib import Path

from ..project.files.state_folder import state_folder
from .ledger import held

SERIES = "series.json"
SERIES_LOCK = "series.lock"
ROUNDS = "rounds"
WRITES = "writes"
SERIES_KEY = "from:"


def _nfc(name: str) -> str:
    """A file name in one Unicode form, so a typed name and a listed one are the same name."""
    return unicodedata.normalize("NFC", name)


def _file(root: Path) -> Path:
    return state_folder(root) / SERIES


def _read(root: Path) -> dict[str, dict]:
    """The records, empty where there are none (= a file that cannot be read says nothing)."""
    try:
        data = json.loads(_file(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    return {ROUNDS: dict(data.get(ROUNDS) or {}), WRITES: dict(data.get(WRITES) or {})}


def _change(root: Path, change) -> None:
    """Read the records, let `change` edit them, and write them whole or not at all, one writer at a time."""
    file = _file(root)
    with held(file.with_name(SERIES_LOCK)):
        records = _read(root)
        change(records)
        handle, written = tempfile.mkstemp(dir=file.parent, prefix=".series-", suffix=".json")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(json.dumps(records, indent=2, sort_keys=True))
            os.replace(written, file)
        except BaseException:
            Path(written).unlink(missing_ok=True)
            raise


def record_round(root: Path, name: str, previous: str) -> None:
    """Remember that the round `name` was started from the round `previous`."""
    def change(records: dict[str, dict]) -> None:
        records[ROUNDS][name] = previous
    _change(root, change)


def record_write(root: Path, manifest: str, out: str) -> None:
    """Remember that the manifest `manifest` (its file name without .toml) wrote the file `out`."""
    out = _nfc(Path(out).name)

    def change(records: dict[str, dict]) -> None:
        written = records[WRITES].setdefault(manifest, [])
        if out not in written:
            written.append(out)
    _change(root, change)


def manifest_that_wrote(root: Path, deck_name: str) -> str | None:
    """The manifest that wrote a file of this name (= the one that wrote it last when several did)."""
    name = _nfc(deck_name)
    found = [manifest for manifest, outs in _read(root)[WRITES].items() if name in outs]
    return found[-1] if found else None


def key_of(root: Path, deck_name: str, building: str | None = None) -> str | None:
    """The key the versions of one deck share, or None when nothing records where this deck came from.

    `building` is the manifest that now has this file as its `out`, when one does; else the manifest that wrote the
    name is looked up. The key names the manifest a chain of rounds began with (= what `round` recorded), and a
    manifest that began none is its own beginning. So the key of a deck does not change when a round is started
    from it, and the names one manifest wrote one after the other share it.
    """
    manifest = building or manifest_that_wrote(root, deck_name)
    if manifest is None:
        return None
    rounds = _read(root)[ROUNDS]
    seen = {manifest}
    while rounds.get(manifest) is not None and rounds[manifest] not in seen:
        manifest = rounds[manifest]
        seen.add(manifest)
    return SERIES_KEY + manifest
