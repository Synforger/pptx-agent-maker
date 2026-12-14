"""What the live preview calls to reorder the pages of a deck and to tell which decks are versions of one deck.

The preview declares the shape (`editable`, `move` and `series`) and imports nothing from here; `__main__` hands one in
when it starts the preview.
"""

from __future__ import annotations

import zipfile
from collections.abc import Sequence
from pathlib import Path

from ..._common.slide import read
from ..files.manifest import Manifest, manifests_building
from ..files.reorder import reordered
from ..files.workspace import Workspace, WorkspaceError
from ...review.series import key_of, manifest_that_wrote
from .move import CheckConfig, MoveError, move_pages


class PreviewEditor:
    """The pages of the decks the toolkit builds, reordered through the manifest that builds each."""

    def __init__(self, check_config: CheckConfig) -> None:
        self._check_config = check_config
        # The manifest that builds a deck no record names, by deck: finding it reads every manifest of the project
        self._builders: dict[Path, tuple[tuple, str | None]] = {}

    def editable(self, pptx: Path) -> bool:
        """Whether one manifest builds this deck and its pages can be moved."""
        try:
            _workspace, manifest = self._built_from(pptx)
            reordered(manifest.source.read_text(encoding="utf-8"), 0, 1)
        except (ValueError, OSError):
            return False
        return True

    def move(self, pptx: Path, moves: Sequence[tuple[int, int]]) -> None:
        """Make the moves one after another and build the deck again, once.

        Each move is (source, target), positions counted from 0 as the moves before it have left them. Raises
        `ValueError` with the reason, in one to three lines, when the pages are not moved.
        """
        workspace, manifest = self._built_from(pptx)
        try:
            # 画面が言う位置は、焼いた資料の頁の位置。manifest と数が違えば、同じ位置が別の頁を指す
            if len(read(pptx)) != len(manifest.entries):
                raise MoveError(f"{manifest.source.name} has changed since {Path(pptx).name} was built — "
                                "build the deck, then move the pages")
            move_pages(workspace, manifest.source, moves, self._check_config)
        except (OSError, KeyError, zipfile.BadZipFile) as reason:  # a file that cannot be read or written
            raise MoveError(f"{Path(pptx).name}: the pages were not moved — {reason}") from reason

    def series(self, pptx: Path) -> str | None:
        """The key the versions of one deck share, or None when the project does not record where this one came from.

        Decks of one chain of rounds (`round`), or written by one manifest under several names, have one key.
        """
        pptx = Path(pptx).resolve()
        try:
            workspace = Workspace.holding(pptx)
        except WorkspaceError:
            return None
        written_by = manifest_that_wrote(workspace.root, pptx.name) or self._builder_of(workspace, pptx)
        return key_of(workspace.root, pptx.name, written_by)

    def _builder_of(self, workspace: Workspace, pptx: Path) -> str | None:
        """The one manifest whose `out` is this deck, for a deck built before the builds recorded their writes."""
        manifests = tuple((path.name, path.stat().st_mtime_ns) for path in workspace.manifests())
        known = self._builders.get(pptx)
        if known is None or known[0] != manifests:
            found = manifests_building(workspace, pptx)
            known = (manifests, found[0].source.stem if len(found) == 1 and found[0].source else None)
            self._builders[pptx] = known
        return known[1]

    def _built_from(self, pptx: Path) -> tuple[Workspace, Manifest]:
        """The project and the one manifest this deck is built from."""
        pptx = Path(pptx).resolve()
        try:
            workspace = Workspace.holding(pptx)
        except WorkspaceError as reason:
            raise MoveError(str(reason)) from reason
        found = manifests_building(workspace, pptx)
        if len(found) != 1:
            names = ", ".join(manifest.source.name for manifest in found)
            raise MoveError(f"{pptx.name} is built by more than one manifest ({names})" if found
                            else f"no manifest of the project builds {pptx.name}")
        if len(found[0].entries) < 2:
            raise MoveError(f"{found[0].source.name} has one page, so there is nothing to move")
        return workspace, found[0]
