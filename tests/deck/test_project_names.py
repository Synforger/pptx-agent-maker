"""A project's folder carries no name of the toolkit or of its owner, in any file, from the first minute.

案件の folder は会社の folder に置かれる。道具の名前と持ち主の名前が 1 file にでも入ると、会社の番人が名前の表で止める。
ここは雛形の全 file と、建てた直後・組んだ後・`refresh` の後の案件の folder の全 file (= 名前と中身。zip の部品も) を見る。

`task test:unit` runs it.
"""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from deck.test_built_names import NAMES  # noqa: E402

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from pptx_agent_maker.project.commands.scaffold import TEMPLATE  # noqa: E402
from pptx_agent_maker.project.files.state_folder import STATE  # noqa: E402


def named_in(folder: Path, *, leave: str = "") -> list[str]:
    """Every place under `folder` that carries a name: a path, a file's text, or a part of a zip file.

    `leave` is a path prefix (from `folder`) that is not looked at.
    """
    found = []
    for path in sorted(folder.rglob("*")):
        relative = path.relative_to(folder).as_posix()
        if leave and relative.startswith(leave):
            continue
        found += [f"{relative}: in the path ({word})" for word in NAMES if word in relative.lower()]
        if not path.is_file():
            continue
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                for part in archive.namelist():
                    found += [f"{relative}!{part}: {word}" for word in NAMES
                              if word in part.lower() or word.encode() in archive.read(part).lower()]
        else:
            found += [f"{relative}: {word}" for word in NAMES if word.encode() in path.read_bytes().lower()]
    return found


class NoNameIsHanded(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = create(Path(self.tmp.name) / "project")

    def _run(self, *argv: str) -> None:
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(0, main(list(argv)), err.getvalue())

    def test_no_file_of_the_template_holds_a_name(self) -> None:
        self.assertEqual([], named_in(TEMPLATE))

    def test_a_project_just_made_holds_no_name(self) -> None:
        self.assertEqual([], named_in(self.root))

    def test_a_project_after_a_build_holds_no_name(self) -> None:
        self._run("build", str(self.root), "example", "--skip-checks")
        self.assertEqual([], named_in(self.root))

    def test_a_project_after_a_refresh_holds_no_name(self) -> None:
        """A project that holds an older toolkit's files (= with the names) is handed the ones without.

        The copies `refresh` keeps of what it replaced are the old files, so they are not looked at.
        """
        (self.root / "Taskfile.yml").write_text('# pptx-agent-maker\nMAKER: "pptx-agent-maker"\n', encoding="utf-8")
        (self.root / ".claude" / "skills" / "deck" / "SKILL.md").unlink()
        self._run("refresh", str(self.root), "--force")
        self.assertEqual([], named_in(self.root, leave=f"{STATE}/replaced/"))


if __name__ == "__main__":
    unittest.main()
