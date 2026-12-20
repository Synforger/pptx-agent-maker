"""The state folder of a project is named in one place, and a project that holds the old name keeps working.

名前は `state_folder.py` の 1 か所だけが持つ。古い名前の folder しか無い案件は、`refresh` が 1 回の改名で
`.deck/` へ移すまで、その folder をそのまま読み書きする (= 新しい名前だけを見ると、焼いた資料を「手で直された」と読んで build が止まる)。
両方在る時は何も書かずに止まる (= どちらかの資料を失わない)。

`task test:unit` runs it.
"""

from __future__ import annotations

import io
import re
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stderr, redirect_stdout
from importlib import import_module
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "preview" / "src"))

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker.project import Workspace, create  # noqa: E402
from pptx_agent_maker.project.files.state_folder import PREVIOUS_STATE, STATE, state_folder  # noqa: E402
from pptx_agent_maker.review.ledger import touched_by_hand  # noqa: E402

SOURCE = REPO / "src" / "pptx_agent_maker"
#: 状態の folder の名前を、コードの文字列に書いた物 (= 名前の在処は 1 file だけ。説明の文の中の言及は数えない)
QUOTED_NAME = re.compile(r"""["'](?:\.deck|\.pptx-agent-maker)(?:["'/]|\b)""")
OWNER = SOURCE / "project" / "files" / "state_folder.py"


class OldFolderOnly(unittest.TestCase):
    """A project made before the folder was renamed: only `PREVIOUS_STATE` is there."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = create(Path(self.tmp.name) / "project")
        (self.root / STATE).rename(self.root / PREVIOUS_STATE)

    def _refresh(self, *, code: int = 0) -> str:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(main(["refresh", str(self.root)]), code, err.getvalue())
        return out.getvalue() + err.getvalue()

    def _contents(self, folder: Path) -> dict[str, bytes]:
        return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}

    def test_refresh_renames_the_old_folder_and_keeps_what_is_in_it(self) -> None:
        (self.root / PREVIOUS_STATE / "pages").mkdir()
        (self.root / PREVIOUS_STATE / "pages" / "kept.txt").write_text("a page picture", encoding="utf-8")
        inside = self._contents(self.root / PREVIOUS_STATE)
        said = self._refresh()
        self.assertFalse((self.root / PREVIOUS_STATE).exists())
        self.assertEqual(inside, self._contents(self.root / STATE))
        self.assertIn(f"moved {PREVIOUS_STATE}/ to {STATE}/", said)
        self.assertIn("already up to date", self._refresh(), "the second refresh has nothing left to move")

    def test_a_refresh_that_stops_on_a_hand_edit_moves_nothing(self) -> None:
        taskfile = self.root / "Taskfile.yml"
        taskfile.write_text(taskfile.read_text(encoding="utf-8") + "# added by hand\n", encoding="utf-8")
        self._refresh(code=1)
        self.assertTrue((self.root / PREVIOUS_STATE).is_dir())
        self.assertFalse((self.root / STATE).exists())

    def test_both_folders_stop_the_refresh_with_nothing_written(self) -> None:
        (self.root / STATE).mkdir()
        (self.root / STATE / "mine.txt").write_text("pages of the new folder", encoding="utf-8")
        before = self._contents(self.root / PREVIOUS_STATE)
        said = self._refresh(code=1)
        self.assertIn(PREVIOUS_STATE, said)
        self.assertIn(STATE, said)
        self.assertEqual(["mine.txt"], [p.name for p in (self.root / STATE).iterdir()])
        self.assertEqual(before, self._contents(self.root / PREVIOUS_STATE))

    def test_the_other_commands_read_the_old_folder_as_it_is(self) -> None:
        """⚠ 新しい名前だけを見ると、焼いた資料が「手で直された」になって build が止まる。"""
        with redirect_stdout(io.StringIO()):
            self.assertEqual(0, main(["build", str(self.root), "example", "--skip-checks"]))
        self.assertEqual(self.root / PREVIOUS_STATE, state_folder(self.root))
        self.assertTrue((self.root / PREVIOUS_STATE / "built.json").is_file())
        self.assertFalse((self.root / STATE).exists(), "a build does not move the folder")
        self.assertFalse(touched_by_hand(self.root / "example.pptx"))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(0, main(["build", str(self.root), "example", "--skip-checks"]),
                             "a second build must not read its own deck as edited by hand")

    def test_the_pages_folder_follows_the_folder_the_project_has(self) -> None:
        self.assertEqual(self.root / PREVIOUS_STATE / "pages", Workspace.load(self.root).pages)
        self._refresh()
        self.assertEqual(self.root / STATE / "pages", Workspace.load(self.root).pages)


class OneName(unittest.TestCase):

    def _named(self, folder: Path, *, leave: Path | None = None) -> list[str]:
        return [f"{path.relative_to(REPO)}:{number}: {line.strip()}"
                for path in sorted(folder.rglob("*.py")) if path != leave
                for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
                if QUOTED_NAME.search(line)]

    def test_only_state_folder_py_writes_the_name_of_the_folder(self) -> None:
        """Every reader takes the name from `STATE`, so changing it there changes it everywhere."""
        self.assertEqual([], self._named(SOURCE, leave=OWNER))

    def test_the_preview_does_not_name_it_either(self) -> None:
        self.assertEqual([], self._named(REPO / "preview" / "src"))


class TheCommand(unittest.TestCase):

    def test_deck_is_the_same_entry_as_the_long_name(self) -> None:
        scripts = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
        self.assertEqual(scripts["pptx-agent-maker"], scripts["deck"])
        module, _, function = scripts["deck"].partition(":")
        self.assertIs(main, getattr(import_module(module), function))

    def test_the_project_files_call_the_command_deck(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = create(Path(tmp.name) / "project")
        self.assertIn('default "deck"', (root / "Taskfile.yml").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
