"""Which decks are versions of one deck, as the project records it: the chain of rounds, and the names one manifest wrote.

The preview asks the editor for the key; decks that share one are moved between by a window that follows the newest.
"""

from __future__ import annotations

import contextlib
import io
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from pptx_agent_maker import __main__ as entry  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from pptx_agent_maker.project.commands.preview_editor import PreviewEditor  # noqa: E402
from pptx_agent_maker.project.files.state_folder import STATE  # noqa: E402
from pptx_agent_maker.review.series import SERIES  # noqa: E402
from deck.test_deck import a_specimen, make_dot  # noqa: E402

def page(title: str) -> str:
    return (f'[[pages]]\nkind = "declare"\ntype = "figure"\ntitle = "{title}"\n'
            'figure = "dot.png"\nfooter = "出所: 試験"\n')


AGENDA_RULE_LIFTED = True

MANIFEST = 'specimen = "specimen.pptx"\nout = "w1.pptx"\nassets = "w1"\n\n' + "\n".join(map(page, ["One", "Two", "Three"]))


class TheSeriesOfADeck(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "project"
        create(self.root)
        make_dot()
        a_specimen(self.root / "specimen.pptx", ["first"])
        (self.root / "w1.toml").write_text(MANIFEST, encoding="utf-8")
        self.editor = PreviewEditor(entry._checks)

    def run_command(self, *argv: str) -> None:
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = entry.main(list(argv))
        self.assertEqual(0, code, said.getvalue())

    def put_assets(self, name: str) -> None:
        assets = self.root / "assets" / name
        assets.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "tests" / "data" / "dot.png", assets / "dot.png")

    def build(self, name: str) -> Path:
        self.put_assets(name)
        self.run_command("build", str(self.root), name)
        return self.root / f"{name}.pptx"

    def series(self, name: str) -> str | None:
        return self.editor.series(self.root / f"{name}.pptx")

    def test_the_decks_of_a_chain_of_rounds_share_a_key(self) -> None:
        self.build("w1")
        self.run_command("round", str(self.root), "w2", "--from", "w1")
        self.build("w2")
        self.run_command("round", str(self.root), "w3", "--from", "w2")
        self.build("w3")
        keys = {self.series(name) for name in ("w1", "w2", "w3")}
        self.assertEqual(1, len(keys), keys)
        self.assertTrue(keys.pop().startswith("from:"))

    def test_a_deck_keeps_its_key_when_a_round_is_started_from_it(self) -> None:
        self.build("w1")
        before = self.series("w1")
        self.run_command("round", str(self.root), "w2", "--from", "w1")
        self.assertEqual(before, self.series("w1"))

    def test_a_round_started_from_a_deck_built_before_anything_was_recorded_still_shares_its_key(self) -> None:
        self.build("w1")
        (self.root / STATE / SERIES).unlink()  # a project from before the builds recorded what they wrote
        self.run_command("round", str(self.root), "w2", "--from", "w1")
        self.build("w2")
        self.assertEqual(self.series("w1"), self.series("w2"))
        self.assertIsNotNone(self.series("w1"))

    def test_two_chains_of_rounds_have_two_keys(self) -> None:
        self.build("w1")
        shutil.copy(self.root / "w1.toml", self.root / "side.toml")
        (self.root / "side.toml").write_text(MANIFEST.replace("w1.pptx", "side.pptx"), encoding="utf-8")
        self.build("side")
        self.run_command("round", str(self.root), "w2", "--from", "w1")
        self.build("w2")
        self.assertNotEqual(self.series("side"), self.series("w2"))

    def test_the_names_one_manifest_wrote_one_after_the_other_share_a_key(self) -> None:
        self.build("w1")
        manifest = self.root / "w1.toml"
        manifest.write_text(MANIFEST.replace('out = "w1.pptx"', 'out = "renamed.pptx"'), encoding="utf-8")
        self.build("w1")
        self.assertTrue((self.root / "renamed.pptx").is_file())
        self.assertIsNotNone(self.series("renamed"))
        self.assertEqual(self.series("w1"), self.series("renamed"))

    def test_a_deck_a_manifest_that_wrote_it_does_not_build_any_more_keeps_its_chain(self) -> None:
        self.build("w1")
        self.run_command("round", str(self.root), "w2", "--from", "w1")
        self.build("w2")
        (self.root / "w2.toml").write_text(
            (self.root / "w2.toml").read_text(encoding="utf-8").replace('out = "w2.pptx"', 'out = "w2b.pptx"'),
            encoding="utf-8")
        self.build("w2")
        self.assertEqual({self.series("w1")}, {self.series("w2"), self.series("w2b")})

    def test_a_deck_written_again_under_its_name_keeps_its_key(self) -> None:
        self.build("w1")
        before = self.series("w1")
        self.build("w1")
        self.assertEqual(before, self.series("w1"))

    def test_a_trial_build_elsewhere_records_nothing(self) -> None:
        self.put_assets("w1")
        self.run_command("build", str(self.root), "w1", "--out", str(self.root / "trial.pptx"))
        self.assertFalse((self.root / STATE / SERIES).exists())
        self.assertIsNone(self.series("trial"))

    def test_a_deck_no_manifest_wrote_has_no_key(self) -> None:
        shutil.copy(self.build("w1"), self.root / "copied.pptx")
        self.assertIsNone(self.series("copied"))

    def test_a_deck_outside_any_project_has_no_key(self) -> None:
        outside = Path(self.tmp.name) / "outside.pptx"
        shutil.copy(self.build("w1"), outside)
        self.assertIsNone(self.editor.series(outside))


if __name__ == "__main__":
    unittest.main()
