"""`build` writes a work file and swaps it in once: the deck's own path is never half-written.

A resident preview drops a deck it cannot read from its list, so a build that opens the deck's path and writes it
for seconds makes the deck vanish from the list. The path must hold the whole earlier deck or the whole new one.
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from deck.test_deck import a_specimen, make_dot  # noqa: E402

MANIFEST = ('specimen = "specimen.pptx"\nout = "deck.pptx"\n\n'
            '[[pages]]\nkind = "declare"\ntype = "figure"\ntitle = "{title}"\nfigure = "dot.png"\n')
WRITING = ("w", "x", "a", "w+", "r+")


class TheDecksOwnPath(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "project"
        create(self.root)
        make_dot()
        a_specimen(self.root / "specimen.pptx", ["first"])
        (self.root / "assets" / "deck").mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "tests" / "data" / "dot.png", self.root / "assets" / "deck" / "dot.png")
        self.deck = self.root / "deck.pptx"
        self.write_manifest("First title")

    def write_manifest(self, title: str) -> None:
        (self.root / "deck.toml").write_text(MANIFEST.format(title=title), encoding="utf-8")

    def build(self) -> tuple[int, str]:
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = main(["build", str(self.root), "deck", "--skip-checks"])
        return code, said.getvalue()

    def built_once(self) -> bytes:
        code, said = self.build()
        self.assertEqual(0, code, said)
        return self.deck.read_bytes()

    def watched_rebuild(self) -> tuple[list[dict], list[Path]]:
        """Rebuild with a new title; what each swap onto the deck's path saw, and each file a zip was opened to write."""
        before = self.deck.read_bytes()
        swaps: list[dict] = []
        opened: list[Path] = []
        real_replace, real_zip = os.replace, zipfile.ZipFile.__init__

        def replace(source, target, *args, **kwargs):
            if Path(target) == self.deck:
                swaps.append({"source": Path(source), "deck_was_untouched": self.deck.read_bytes() == before,
                              "source_is_whole": zipfile.ZipFile(source).testzip() is None,
                              "pptx_files": sorted(p.name for p in self.deck.parent.glob("*.pptx"))})
            return real_replace(source, target, *args, **kwargs)

        def zip_init(zipped, file, mode="r", *args, **kwargs):
            if mode in WRITING and isinstance(file, (str, os.PathLike)):
                opened.append(Path(file))
            return real_zip(zipped, file, mode, *args, **kwargs)

        self.write_manifest("Second title")
        with mock.patch("os.replace", replace), mock.patch.object(zipfile.ZipFile, "__init__", zip_init):
            code, said = self.build()
        self.assertEqual(0, code, said)
        self.assertNotEqual(before, self.deck.read_bytes(), "the new title must change the deck")
        return swaps, opened

    def test_the_deck_is_swapped_in_once_and_is_the_earlier_deck_until_then(self) -> None:
        self.built_once()
        swaps, _ = self.watched_rebuild()
        self.assertEqual(1, len(swaps))
        self.assertTrue(swaps[0]["deck_was_untouched"])
        self.assertTrue(swaps[0]["source_is_whole"])

    def test_no_zip_is_opened_to_write_on_the_decks_own_path(self) -> None:
        self.built_once()
        _, opened = self.watched_rebuild()
        self.assertTrue(opened, "the build writes a zip somewhere")
        self.assertNotIn(self.deck, opened)

    def test_the_first_build_writes_no_deck_path_either(self) -> None:
        swaps: list[Path] = []
        opened: list[Path] = []
        real_replace, real_zip = os.replace, zipfile.ZipFile.__init__

        def replace(source, target, *args, **kwargs):
            swaps.append(Path(target))
            return real_replace(source, target, *args, **kwargs)

        def zip_init(zipped, file, mode="r", *args, **kwargs):
            if mode in WRITING and isinstance(file, (str, os.PathLike)):
                opened.append(Path(file))
            return real_zip(zipped, file, mode, *args, **kwargs)

        with mock.patch("os.replace", replace), mock.patch.object(zipfile.ZipFile, "__init__", zip_init):
            self.built_once()
        self.assertEqual(1, swaps.count(self.deck))
        self.assertNotIn(self.deck, opened)

    def test_the_work_file_is_not_named_like_a_deck(self) -> None:
        self.built_once()
        swaps, _ = self.watched_rebuild()
        work = swaps[0]["source"]
        self.assertEqual(self.deck.parent, work.parent)
        self.assertEqual("deck.pptx.building", work.name)
        self.assertFalse(work.name.lower().endswith(".pptx"))
        self.assertEqual(["deck.pptx", "specimen.pptx"], swaps[0]["pptx_files"])

    def test_a_build_that_stops_leaves_the_earlier_deck_whole_and_no_work_file(self) -> None:
        earlier = self.built_once()
        self.write_manifest("Second title")
        with mock.patch("pptx_agent_maker.deck.build.write_sections", side_effect=RuntimeError("stopped")):
            code, said = self.build()
        self.assertEqual(1, code, said)
        self.assertIn("stopped", said)
        self.assertEqual(earlier, self.deck.read_bytes())
        self.assertEqual(["deck.pptx"], sorted(p.name for p in self.root.glob("deck.pptx*")))

    def test_a_first_build_that_stops_leaves_no_deck_and_no_work_file(self) -> None:
        with mock.patch("pptx_agent_maker.deck.build.write_sections", side_effect=RuntimeError("stopped")):
            code, said = self.build()
        self.assertEqual(1, code, said)
        self.assertIn("stopped", said)
        self.assertEqual([], sorted(p.name for p in self.root.glob("deck.pptx*")))


if __name__ == "__main__":
    unittest.main()
