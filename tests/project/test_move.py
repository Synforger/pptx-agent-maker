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
from pptx_agent_maker.project.commands import move as move_module  # noqa: E402
from pptx_agent_maker.project.commands.move import LOCK, MoveError, move_page, move_pages  # noqa: E402
from pptx_agent_maker.project.commands.preview_editor import PreviewEditor  # noqa: E402
from pptx_agent_maker.project.files.workspace import Workspace  # noqa: E402
from pptx_agent_maker.project.files.state_folder import STATE  # noqa: E402
from pptx_agent_maker.review.ledger import touched_by_hand  # noqa: E402
from deck.test_deck import a_specimen, make_dot  # noqa: E402

AGENDA_RULE_LIFTED = True


def page(title: str) -> str:
    return (f'# about {title}\n[[pages]]\nkind = "declare"\ntype = "figure"\ntitle = "{title}"\n'
            'figure = "dot.png"\nfooter = "出所: 試験"\n')


MANIFEST = 'specimen = "specimen.pptx"\nout = "deck.pptx"\n\n' + "\n".join(map(page, ["One", "Two", "Three"]))


class Project(unittest.TestCase):

    written = MANIFEST
    #: what a project adds to the settings it was created with
    settings = ""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "project"
        create(self.root)
        with (self.root / "workspace.toml").open("a", encoding="utf-8") as settings:
            settings.write(self.settings)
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

    def move_all(self, moves: list[tuple[int, int]], check_config=entry._checks) -> Path:
        return move_pages(Workspace.load(self.root), self.manifest, moves, check_config)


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
        self.editor.move(self.deck, [(0, 2)])
        self.assertEqual(["Two", "Three", "One"], self.titles())

    def test_a_deck_no_manifest_builds_cannot_be_edited(self) -> None:
        other = self.root / "other.pptx"
        shutil.copy(self.deck, other)
        self.assertFalse(self.editor.editable(other))
        with self.assertRaisesRegex(ValueError, "no manifest of the project builds other.pptx"):
            self.editor.move(other, [(0, 1)])

    def test_a_deck_outside_any_project_cannot_be_edited(self) -> None:
        outside = Path(self.tmp.name) / "outside.pptx"
        shutil.copy(self.deck, outside)
        self.assertFalse(self.editor.editable(outside))

    def test_a_deck_two_manifests_build_cannot_be_edited(self) -> None:
        (self.root / "again.toml").write_text(MANIFEST, encoding="utf-8")
        self.assertFalse(self.editor.editable(self.deck))

    def test_a_deck_that_cannot_be_read_is_refused_with_a_reason(self) -> None:
        self.deck.write_bytes(b"half written")
        with self.assertRaisesRegex(ValueError, "the pages were not moved"):
            self.editor.move(self.deck, [(0, 1)])
        self.assertEqual(MANIFEST.encode(), self.manifest.read_bytes())

    def test_a_manifest_with_a_page_the_built_deck_lacks_is_not_moved(self) -> None:
        longer = MANIFEST + "\n" + page("Four")
        self.manifest.write_text(longer, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "has changed since deck.pptx was built"):
            self.editor.move(self.deck, [(0, 1)])
        self.assertEqual(longer, self.manifest.read_text(encoding="utf-8"))


class SeveralMovesAtOnce(Project):

    def assert_nothing_moved(self, deck_before: bytes) -> None:
        self.assertEqual(MANIFEST.encode(), self.manifest.read_bytes())
        self.assertEqual(deck_before, self.deck.read_bytes())
        self.assertEqual([], list(self.root.glob(".*.tmp")))

    def test_they_are_made_in_turn_and_built_once(self) -> None:
        with mock.patch.object(move_module, "build", wraps=move_module.build) as build:
            self.move_all([(2, 0), (2, 1)])
        self.assertEqual(1, build.call_count)
        self.assertEqual(["Three", "Two", "One"], self.titles())
        self.assertEqual([], list(self.root.glob(".*.tmp")))

    def test_moves_that_undo_one_another_build_nothing(self) -> None:
        with mock.patch.object(move_module, "build", wraps=move_module.build) as build:
            self.move_all([(0, 2), (2, 0)])
        self.assertEqual(0, build.call_count)
        self.assertEqual(MANIFEST.encode(), self.manifest.read_bytes())

    def test_no_move_at_all_is_refused(self) -> None:
        before = self.deck.read_bytes()
        with self.assertRaisesRegex(MoveError, "there is no move to make"):
            self.move_all([])
        self.assert_nothing_moved(before)

    def test_one_move_of_a_page_there_is_not_refuses_them_all(self) -> None:
        before = self.deck.read_bytes()
        for moves, missing in (([(3, 0)], 4), ([(0, 5)], 6), ([(2, 0), (0, 9)], 10)):
            with self.subTest(moves=moves), self.assertRaisesRegex(MoveError, f"there is no page {missing}:"):
                self.move_all(moves)
        self.assert_nothing_moved(before)

    def test_moves_that_will_not_do_leave_the_manifest_and_the_deck(self) -> None:
        before = self.deck.read_bytes()
        refusing = lambda *given: {**entry._checks(*given), "avoid": {"Three": "3"}}  # noqa: E731
        with self.assertRaisesRegex(MoveError, "the deck fails 1 check"):
            self.move_all([(2, 0), (2, 1)], refusing)
        self.assert_nothing_moved(before)


CHAPTERS = ('[["Method", ["One", "Two"]], ["Results", ["Three", "Four"]], '
            '["Appendix", ["Five", "Six"]]]')


def cards(chapter: int, more: str = "") -> str:
    return (f'[[pages]]\nkind = "declare"\ntype = "agenda"\ntitle = "Agenda"\nhighlight = {chapter}\n'
            f'look = "cards"\n{more}buckets = {CHAPTERS}\n')


APPENDIX = '[[pages]]\nkind = "declare"\ntype = "agenda"\nappendix = true\n'


class ManyMovesOfADeckWithAgendas(Project):
    """Two chapters and an appendix: 0 agenda, One, Two, 3 agenda (marks Four), Three, Four, 6 appendix, Five, Six."""

    written = ('specimen = "specimen.pptx"\nout = "deck.pptx"\n\n'
               + "\n".join([cards(1), page("One"), page("Two"), cards(2, "highlight_item = 2\n"), page("Three"),
                            page("Four"), APPENDIX, page("Five"), page("Six")]))
    # the specimen's own accent is too pale on a card to pass the contrast check
    settings = '\n[theme.palette]\naccent = "1F4E79"\n'

    def start_over(self) -> None:
        self.manifest.write_text(self.written, encoding="utf-8")
        code, said = self.run_command("build", str(self.root), "deck")
        self.assertEqual(0, code, said)

    def chapters(self) -> list[list[str]]:
        """The items the first agenda lists, chapter by chapter."""
        buckets = tomllib.loads(self.manifest.read_text(encoding="utf-8"))["pages"][0]["buckets"]
        return [items for _, items in buckets]

    def test_moves_made_together_write_what_the_moves_one_by_one_write(self) -> None:
        moves = [(4, 1), (7, 5), (2, 8)]  # Three up into Method, Five up into Results, One down into the appendix
        for source, target in moves:
            self.move(source, target)
        one_by_one, titles = self.manifest.read_text(encoding="utf-8"), self.titles()

        self.start_over()
        with mock.patch.object(move_module, "build", wraps=move_module.build) as build:
            self.move_all(moves)
        self.assertEqual(1, build.call_count)
        self.assertEqual(one_by_one, self.manifest.read_text(encoding="utf-8"))
        self.assertEqual(titles, self.titles())
        # the items went with their pages, and the mark stayed on Four
        self.assertEqual([["Three", "Two"], ["Four", "Five"], ["Six", "One"]], self.chapters())
        marked = next(said for said in tomllib.loads(one_by_one)["pages"] if "highlight_item" in said)
        self.assertEqual(1, marked["highlight_item"])

    def test_a_page_and_the_agenda_beside_it_changing_places_goes_by_which_one_was_moved(self) -> None:
        # the same order either way: Two moved below the second agenda, or that agenda moved above Two
        for (source, target), items in (((2, 3), [["One"], ["Two", "Three", "Four"]]),
                                        ((3, 2), [["One", "Two"], ["Three", "Four"]])):
            with self.subTest(source=source, target=target):
                self.start_over()
                code, said = self.run_command("move", str(self.manifest), str(source + 1), str(target + 1))
                self.assertEqual(0, code, said)
                by_command = self.manifest.read_text(encoding="utf-8")

                self.start_over()
                self.move_all([(source, target)])
                self.assertEqual(by_command, self.manifest.read_text(encoding="utf-8"))
                self.assertEqual(items, self.chapters()[:2])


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
