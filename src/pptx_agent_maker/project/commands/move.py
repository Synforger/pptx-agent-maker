"""Reordering the pages of a deck: rewrite its manifest, build and check, and put both back if the new order will not do.

`move_page` (one page) is called by the `move` command, `reorder_pages` (the whole order) by the live preview's editor.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

from ..._common.slide import first_slide_number
from ...checks import run_built, stopping
from ...deck.build import build, theme_of
from ...deck.sections import _is_agenda, followed
from ...layout.tokens import Theme
from ...review.ledger import STATE, held, remember
from ..files.manifest import Manifest
from ..files.reorder import reordered, single_moves, with_items
from ..files.workspace import Workspace

#: The file in the project's state folder that moves take in turn, from reading the manifest to the end of the build
LOCK = "manifest.lock"
#: A reason is shown in a corner of the preview: this many lines of this many characters at most
REASON_LINES = 3
REASON_CHARS = 200

#: What the checks of a build are asked for (= the same call `build` makes)
CheckConfig = Callable[[Workspace, Manifest, Theme], dict]
#: The single moves to make, as (source, target) applied one after another, once the manifest has been read
Moves = Callable[[Manifest], Sequence[tuple[int, int]]]


class MoveError(ValueError):
    """The page was not moved, and the manifest is as it was."""


def move_page(workspace: Workspace, manifest_path: Path, source: int, target: int,
              check_config: CheckConfig) -> Path:
    """Move the page at `source` so that it ends up at `target` (both count from 0), build, and return the deck.

    The items the agendas list for the page go with it (= `deck/sections.py`, `followed`). The manifest and the deck are left as they were when the new order cannot be built or fails a check that
    stops a build; a deck edited by hand or open in PowerPoint is not written over.
    """
    return _rewrite(workspace, manifest_path, lambda manifest: [(source, target)], check_config)


def reorder_pages(workspace: Workspace, manifest_path: Path, order: Sequence[int],
                  check_config: CheckConfig) -> Path:
    """Put all the pages in a new order, build once, and return the deck.

    `order[i]` is where the page that ends up at `i` stands now, counted from 0. The order is taken as the fewest
    single moves that make it, and the agendas' items follow each as in `move_page`. Where moving an agenda page and
    moving the page beside it give the same order, the other page is the one moved, so its item goes with it.
    The manifest and the deck are left as they were in the same cases as for `move_page`.
    """
    wanted = list(order)

    def moves(manifest: Manifest) -> list[tuple[int, int]]:
        count = len(manifest.entries)
        if sorted(wanted) != list(range(count)):
            raise MoveError(f"the new order does not name each of the {count} pages of "
                            f"{manifest.source.name} once\n"
                            "if the deck was rebuilt while you were editing, move the pages again")
        agendas = {position for position, entry in enumerate(manifest.entries) if _is_agenda(entry)}
        return single_moves(wanted, agendas)

    return _rewrite(workspace, manifest_path, moves, check_config)


def _rewrite(workspace: Workspace, manifest_path: Path, moves: Moves, check_config: CheckConfig) -> Path:
    """Make the moves in the manifest's text, then build and check what they add up to."""
    path = Path(manifest_path).resolve()
    with held(workspace.root / STATE / LOCK):
        written = path.read_bytes()
        try:
            manifest = Manifest.load(path)
            deck = workspace.out(manifest.out)
            text = written.decode("utf-8")
            for number, (source, target) in enumerate(moves(manifest)):
                if number:  # the agendas are read from the pages as the moves so far have left them
                    manifest = _read_as(path, text)
                text = reordered(with_items(text, followed(manifest, source, target)), source, target)
            moved = text.encode("utf-8")
        except ValueError as reason:
            raise MoveError(_short(reason)) from reason
        if moved == written:
            return deck
        built = deck.read_bytes() if deck.is_file() else None
        _write_whole(path, moved)
        try:
            _build_and_check(workspace, path, check_config)
        except BaseException as reason:
            _write_whole(path, written)
            _put_back(deck, built)
            if not isinstance(reason, Exception):
                raise
            raise MoveError(_short(reason)) from reason
    return deck


def _read_as(path: Path, text: str) -> Manifest:
    """What `text` says as a manifest beside `path` (= where the project's recipes are read from).

    The file it is read through does not end in `.toml`, so it is never taken for a manifest of the project.
    """
    handle, staged = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(text.encode("utf-8"))
        return Manifest.load(staged)
    finally:
        Path(staged).unlink(missing_ok=True)


def _build_and_check(workspace: Workspace, path: Path, check_config: CheckConfig) -> None:
    """Build the manifest as `build` does, and stop on what would end `build` with 1."""
    manifest = Manifest.load(path)
    deck = build(workspace, manifest)
    theme = theme_of(workspace, manifest)
    stops = stopping(run_built(deck, manifest, theme, check_config(workspace, manifest, theme)))
    if stops:
        first_number = first_slide_number(deck)
        raise MoveError(f"in this order the deck fails {len(stops)} check(s):\n"
                        + "\n".join(finding.render(first_number) for finding in stops[:REASON_LINES - 1]))


def _short(reason: Exception) -> str:
    """The first lines of why, cut to what the preview has room for."""
    lines = [line.strip() for line in str(reason).splitlines() if line.strip()]
    return "\n".join(line if len(line) <= REASON_CHARS else line[:REASON_CHARS - 1] + "…"
                     for line in lines[:REASON_LINES]) or type(reason).__name__


def _put_back(deck: Path, built: bytes | None) -> None:
    """The deck as it was before the move (= untouched when the build stopped before writing it)."""
    if built is None:
        deck.unlink(missing_ok=True)
    elif not deck.is_file() or deck.read_bytes() != built:
        _write_whole(deck, built)
        remember(deck)


def _write_whole(path: Path, data: bytes) -> None:
    """Write the file whole or not at all, keeping its permissions."""
    handle, staged = tempfile.mkstemp(dir=path.parent, prefix=f".{path.stem}-", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        if path.exists():
            shutil.copymode(path, staged)
        os.replace(staged, path)
    finally:
        Path(staged).unlink(missing_ok=True)
