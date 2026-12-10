"""Moving a page of a deck, from the command and from the preview's editor: the deck is built in the new
order, and when it cannot be, the manifest and the deck are left as they were.

`task test:unit` runs it.
"""

from __future__ import annotations

import contextlib
import fcntl
import io
import shutil
import sys
import tempfile
import threading
import tomllib
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from pptx_agent_maker import __main__ as entry  # noqa: E402
from pptx_agent_maker._common.slide import read  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from pptx_agent_maker.project.commands.move import LOCK, MoveError, move_page  # noqa: E402
from pptx_agent_maker.project.commands.preview_editor import PreviewEditor  # noqa: E402
from pptx_agent_maker.project.files.workspace import Workspace  # noqa: E402
from pptx_agent_maker.review.ledger import STATE, touched_by_hand  # noqa: E402
from deck.test_deck import a_specimen, make_dot  # noqa: E402

AGENDA_RULE_LIFTED = True


def page(title: str) -> str:
    return (f'# about {title}\n[[pages]]\nkind = "declare"\ntype = "figure"\ntitle = "{title}"\n'
            'figure = "dot.png"\nfooter = "出所: 試験"\n')


MANIFEST = 'specimen = "specimen.pptx"\nout = "deck.pptx"\n\n' + "\n".join(map(page, ["One", "Two", "Three"]))


class Project(unittest.TestCase):

    written = MANIFEST

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "project"
        create(self.root)
        make_dot()
        a_specimen(self.root / "specimen.pptx", ["first"])
        (self.root / "assets" / "deck").mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "tests" / "data" / "dot.png", self.root / "assets" / "deck" / "dot.png")
        self.manifest = self.root / "deck.toml"
        self.manifest.write_text(self.written, encoding="utf-8")
        self.deck = self.root / "deck.pptx"
        code, said = self.run_command("build", str(self.root), "deck")
        self.assertEqual(0, code, said)

    def run_command(self, *argv: str) -> tuple[int, str]:
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = entry.main(list(argv))
        return code, said.getvalue()

    def titles(self) -> list[str]:
        return [slide.headline() for slide in read(self.deck)]

    def move(self, source: int, target: int, check_config=entry._checks) -> Path:
        return move_page(Workspace.load(self.root), self.manifest, source, target, check_config)


class TheCommand(Project):

    def test_it_counts_pages_from_one_and_builds_the_new_order(self) -> None:
        code, said = self.run_command("move", str(self.manifest), "3", "1")
        self.assertEqual(0, code, said)
        self.assertIn("moved page 3 to 1; built", said)
        self.assertEqual(["Three", "One", "Two"], self.titles())
        self.assertEqual('specimen = "specimen.pptx"\nout = "deck.pptx"\n\n'
                         + "\n".join(map(page, ["Three", "One", "Two"])),
                         self.manifest.read_text(encoding="utf-8"))

    def test_the_manifest_may_be_named_without_its_suffix(self) -> None:
        code, said = self.run_command("move", str(self.root / "deck"), "1", "2")
        self.assertEqual(0, code, said)
        self.assertEqual(["Two", "One", "Three"], self.titles())

    def test_a_page_that_does_not_exist_ends_with_1_and_changes_nothing(self) -> None:
        code, said = self.run_command("move", str(self.manifest), "4", "1")
        self.assertEqual(1, code)
        self.assertIn("there is no page 4", said)
        self.assertEqual(MANIFEST.encode(), self.manifest.read_bytes())


class WhenTheNewOrderWillNotDo(Project):

    def assert_nothing_moved(self, deck_before: bytes) -> None:
        self.assertEqual(MANIFEST.encode(), self.manifest.read_bytes())
        self.assertEqual(deck_before, self.deck.read_bytes())
        self.assertEqual([], list(self.root.glob(".*.tmp")))

    def test_a_build_that_stops_leaves_the_manifest_byte_for_byte(self) -> None:
        before = self.deck.read_bytes()
        (self.root / "assets" / "deck" / "dot.png").unlink()
        with self.assertRaisesRegex(MoveError, "asset not found"):
            self.move(2, 0)
        self.assert_nothing_moved(before)

    def test_a_check_that_stops_a_build_puts_the_deck_back_too(self) -> None:
        before = self.deck.read_bytes()
        refusing = lambda *given: {**entry._checks(*given), "avoid": {"Three": "3"}}  # noqa: E731
        with self.assertRaisesRegex(MoveError, "the deck fails 1 check"):
            self.move(2, 0, refusing)
        self.assert_nothing_moved(before)
        self.assertFalse(touched_by_hand(self.deck), "the deck put back is still the toolkit's own")

    def test_the_reason_is_at_most_three_lines(self) -> None:
        refusing = lambda *given: {**entry._checks(*given), "avoid": {"One": "1", "Two": "2", "Three": "3"}}  # noqa: E731
        with self.assertRaises(MoveError) as caught:
            self.move(2, 0, refusing)
        self.assertLessEqual(len(str(caught.exception).splitlines()), 3)

    def test_a_deck_edited_by_hand_is_not_written_over(self) -> None:
        self.deck.write_bytes(self.deck.read_bytes() + b"edited in PowerPoint")
        edited = self.deck.read_bytes()
        with self.assertRaisesRegex(MoveError, "edited by hand"):
            self.move(2, 0)
        self.assert_nothing_moved(edited)

    def test_a_deck_open_in_powerpoint_is_not_written_over(self) -> None:
        before = self.deck.read_bytes()
        (self.root / "~$deck.pptx").write_bytes(b"")
        with self.assertRaisesRegex(MoveError, "open in PowerPoint"):
            self.move(2, 0)
        self.assert_nothing_moved(before)

    def test_a_move_waits_for_the_one_that_holds_the_manifest(self) -> None:
        lock = self.root / STATE / LOCK
        lock.parent.mkdir(exist_ok=True)
        moving = threading.Thread(target=self.move, args=(2, 0))
        with lock.open("a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            moving.start()
            moving.join(0.5)
            self.assertTrue(moving.is_alive())
            self.assertEqual(MANIFEST.encode(), self.manifest.read_bytes(), "nothing is written while it waits")
        moving.join()
        self.assertEqual(["Three", "One", "Two"], self.titles())


class ThePreviewsEditor(Project):

    def setUp(self) -> None:
        super().setUp()
        self.editor = PreviewEditor(entry._checks)

    def test_a_deck_a_manifest_builds_can_be_edited(self) -> None:
        self.assertTrue(self.editor.editable(self.deck))

    def test_it_counts_pages_from_zero_and_returns_with_the_deck_written(self) -> None:
        self.editor.move(self.deck, 0, 2)
        self.assertEqual(["Two", "Three", "One"], self.titles())

    def test_a_deck_no_manifest_builds_cannot_be_edited(self) -> None:
        other = self.root / "other.pptx"
        shutil.copy(self.deck, other)
        self.assertFalse(self.editor.editable(other))
        with self.assertRaisesRegex(ValueError, "no manifest of the project builds other.pptx"):
            self.editor.move(other, 0, 1)

    def test_a_deck_outside_any_project_cannot_be_edited(self) -> None:
        outside = Path(self.tmp.name) / "outside.pptx"
        shutil.copy(self.deck, outside)
        self.assertFalse(self.editor.editable(outside))

    def test_a_deck_two_manifests_build_cannot_be_edited(self) -> None:
        (self.root / "again.toml").write_text(MANIFEST, encoding="utf-8")
        self.assertFalse(self.editor.editable(self.deck))

    def test_a_deck_that_cannot_be_read_is_refused_with_a_reason(self) -> None:
        self.deck.write_bytes(b"half written")
        with self.assertRaisesRegex(ValueError, "the page was not moved"):
            self.editor.move(self.deck, 0, 1)
        self.assertEqual(MANIFEST.encode(), self.manifest.read_bytes())

    def test_a_manifest_with_a_page_the_built_deck_lacks_is_not_moved(self) -> None:
        longer = MANIFEST + "\n" + page("Four")
        self.manifest.write_text(longer, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "has changed since deck.pptx was built"):
            self.editor.move(self.deck, 0, 1)
        self.assertEqual(longer, self.manifest.read_text(encoding="utf-8"))


def agenda(chapter: int, buckets: str) -> str:
    return (f'[[pages]]\nkind = "declare"\ntype = "agenda"\ntitle = "Agenda"\nhighlight = {chapter}\n'
            f'buckets = {buckets}\n')


BUCKETS = '[["Method", ["One"]], ["Results", ["Two", "Three"]]]'


class APageThatChangesChapter(Project):

    written = ('specimen = "specimen.pptx"\nout = "deck.pptx"\n\n'
               + "\n".join([agenda(1, BUCKETS), page("One"), agenda(2, BUCKETS), page("Two"), page("Three")]))

    def test_the_deck_is_built_with_the_item_under_its_new_chapter(self) -> None:
        code, said = self.run_command("move", str(self.manifest), "5", "2")
        self.assertEqual(0, code, said)
        pages = tomllib.loads(self.manifest.read_text(encoding="utf-8"))["pages"]
        expected = [["Method", ["Three", "One"]], ["Results", ["Two"]]]
        self.assertEqual([expected, expected], [pages[0]["buckets"], pages[3]["buckets"]])
        self.assertEqual(["Agenda", "Three", "One", "Agenda", "Two"], self.titles())


class HandingTheEditorToThePreview(unittest.TestCase):

    def test_a_preview_that_takes_an_editor_is_given_one(self) -> None:
        def serve(board, port, no_open, editor=None):
            return 0

        self.assertIsInstance(entry._editor_for(serve)["editor"], PreviewEditor)

    def test_a_preview_that_takes_none_is_given_none(self) -> None:
        def serve(board, port, no_open):
            return 0

        self.assertEqual({}, entry._editor_for(serve))

    def test_one_project_is_served_with_the_editor_and_without_its_specimen(self) -> None:
        served = []

        def serve(deckset, port, no_open, editor=None):
            served.append((deckset, editor))
            return 0

        preview_entry, _state = entry._preview_package()
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve() / "project"
            create(root)
            with mock.patch.object(preview_entry, "serve", serve), mock.patch.object(entry, "_watch_the_toolkit"):
                self.assertEqual(0, entry.main(["preview", str(root), "--no-open"]))
        deckset, editor = served[0]
        self.assertEqual(root, deckset.source)
        self.assertIsInstance(editor, PreviewEditor)


if __name__ == "__main__":
    unittest.main()
