"""Handing an existing project what a newer toolkit carries.

⚠ `init` の時点で写した task と手順書は、ツールを更新しても案件に届かない。ここは
ツールが持つ file だけが最新になり、案件の file は 1 バイトも変わらないことを見る。

⚠ 案件で手を入れた `Taskfile.yml` は、`refresh` が黙って置き換えて、足した検査の行が消えた。
手の入った file は、消える行を見せて止まる。案件の足し場 (`Taskfile.project.yml`) は触らない。
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from pptx_agent_maker.project.commands.owned_record import RECORD  # noqa: E402
from pptx_agent_maker.project.commands.scaffold import TEMPLATE  # noqa: E402

PROJECT_TASKFILE = "Taskfile.project.yml"
HAND_ADDED = "      - python3 scripts/check_words.py"


class Refreshing(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = create(Path(self.tmp.name) / "project")
        (self.root / "w1.toml").write_text("# the project's own", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run(self, *extra: str, code: int = 0) -> str:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(main(["refresh", str(self.root), *extra]), code, err.getvalue())
        return out.getvalue() + err.getvalue()

    def _project_files(self) -> dict[str, str]:
        owned = {"Taskfile.yml", "_README.md"}
        return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file()
                and p.relative_to(self.root).as_posix() not in owned
                and not p.relative_to(self.root).as_posix().startswith((".claude/", ".pptx-agent-maker/"))}

    def _written_by_an_older_toolkit(self, relative: str, text: str) -> None:
        """Put `text` there as an older toolkit's own version: the record says the toolkit wrote it."""
        (self.root / relative).write_text(text, encoding="utf-8")
        record = json.loads((self.root / RECORD).read_text(encoding="utf-8"))
        record[relative] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        (self.root / RECORD).write_text(json.dumps(record), encoding="utf-8")

    def _edited_by_hand(self) -> str:
        """The Taskfile with a line a project added after its build; return the text."""
        text = (self.root / "Taskfile.yml").read_text(encoding="utf-8")
        text = text.replace("      - task: project:after-build\n", f"      - task: project:after-build\n{HAND_ADDED}\n")
        (self.root / "Taskfile.yml").write_text(text, encoding="utf-8")
        return text

    def test_a_project_made_by_an_older_toolkit_gets_the_new_tasks_and_skill(self) -> None:
        self._written_by_an_older_toolkit("Taskfile.yml", "version: '3'\ntasks: {}\n")  # 古いツールの口
        (self.root / ".claude/skills/deck/reference.md").unlink()
        before = self._project_files()
        said = self._run()
        self.assertEqual((self.root / "Taskfile.yml").read_bytes(), (TEMPLATE / "Taskfile.yml").read_bytes())
        self.assertTrue((self.root / ".claude/skills/deck/reference.md").is_file())
        self.assertIn("refreshed Taskfile.yml", said)
        self.assertEqual(self._project_files(), before, "a file of the project was touched")

    def test_what_it_replaced_is_kept(self) -> None:
        self._written_by_an_older_toolkit("Taskfile.yml", "# an older Taskfile")
        self._run()
        kept = list((self.root / ".pptx-agent-maker" / "replaced").rglob("Taskfile.yml"))
        self.assertEqual([p.read_text(encoding="utf-8") for p in kept], ["# an older Taskfile"])

    def test_an_up_to_date_project_is_left_alone(self) -> None:
        self.assertIn("already up to date", self._run())
        self.assertFalse((self.root / ".pptx-agent-maker" / "replaced").exists())

    def test_init_records_what_it_wrote(self) -> None:
        record = json.loads((self.root / RECORD).read_text(encoding="utf-8"))
        self.assertIn("Taskfile.yml", record)
        self.assertIn(".claude/skills/deck/SKILL.md", record)
        self.assertEqual(record["Taskfile.yml"], hashlib.sha256((TEMPLATE / "Taskfile.yml").read_bytes()).hexdigest())
        self.assertNotIn(PROJECT_TASKFILE, record, "the project's own Taskfile is not the toolkit's")

    def test_a_file_edited_by_hand_is_not_replaced_and_the_lines_it_would_lose_are_told(self) -> None:
        """⚠ 案件が build の後に足した検査の行が、`refresh` で黙って消えた。"""
        edited = self._edited_by_hand()
        self._written_by_an_older_toolkit("_README.md", "# an older README")  # 手は入っていない、古いだけ
        said = self._run(code=1)
        self.assertEqual((self.root / "Taskfile.yml").read_text(encoding="utf-8"), edited)
        self.assertIn(HAND_ADDED, said)
        self.assertIn("Taskfile.yml", said)
        self.assertIn("Taskfile.project.yml", said)
        self.assertIn("--force", said)
        self.assertEqual((self.root / "_README.md").read_text(encoding="utf-8"), "# an older README",
                         "a stop writes nothing, not even the files nobody edited")
        self.assertFalse((self.root / ".pptx-agent-maker" / "replaced").exists())

    def test_force_replaces_an_edited_file_and_keeps_the_old_one(self) -> None:
        edited = self._edited_by_hand()
        self._run("--force")
        self.assertEqual((self.root / "Taskfile.yml").read_bytes(), (TEMPLATE / "Taskfile.yml").read_bytes())
        kept = list((self.root / ".pptx-agent-maker" / "replaced").rglob("Taskfile.yml"))
        self.assertEqual([p.read_text(encoding="utf-8") for p in kept], [edited])
        self.assertIn("already up to date", self._run(), "the record was written again, so the next refresh is quiet")

    def test_a_project_with_no_record_stops_only_when_a_line_would_be_lost(self) -> None:
        """記録より前に建てた案件 ― 新しい版に無い行が 1 行でも在る file だけが止まる。"""
        (self.root / RECORD).unlink()
        self._edited_by_hand()
        said = self._run(code=1)
        self.assertIn(HAND_ADDED, said)

        (self.root / "Taskfile.yml").write_text("version: '3'\n", encoding="utf-8")  # 新しい版の行だけ、足りない
        self._run()
        self.assertEqual((self.root / "Taskfile.yml").read_bytes(), (TEMPLATE / "Taskfile.yml").read_bytes())
        self.assertTrue((self.root / RECORD).is_file(), "the replaced files are recorded from then on")

    def test_the_project_own_taskfile_is_not_touched_and_is_put_down_when_missing(self) -> None:
        own = self.root / PROJECT_TASKFILE
        own.write_text("version: '3'\ntasks:\n  after-build:\n    cmds:\n      - echo mine\n", encoding="utf-8")
        self._written_by_an_older_toolkit("Taskfile.yml", "version: '3'\n")
        before = own.read_bytes()
        self._run()
        self.assertEqual(own.read_bytes(), before)

        own.unlink()
        said = self._run()
        self.assertEqual(own.read_bytes(), (TEMPLATE / PROJECT_TASKFILE).read_bytes())
        self.assertIn(f"added {PROJECT_TASKFILE}", said)

    def _build(self) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            main(["build", str(self.root), "example"])
        return out.getvalue()

    def test_a_build_says_when_the_project_holds_an_older_skill(self) -> None:
        """⚠ 案件の手順書が古いまま組まれた。build も check も何も言わず、版の文字も同じだった。"""
        self.assertNotIn("task refresh", self._build())
        self._written_by_an_older_toolkit(".claude/skills/deck/craft.md", "# an older craft")
        self.assertIn("note: 1 of the toolkit's files in this project differ", self._build())
        self._run()
        self.assertNotIn("task refresh", self._build())


@unittest.skipUnless(shutil.which("task"), "needs the task runner")
class TheProjectsOwnChecksRunAfterABuild(unittest.TestCase):
    """案件が `Taskfile.project.yml` の `after-build` に足した行は、`task build` の後に走り、`refresh` の後も残る。"""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = create(Path(self.tmp.name) / "project")
        maker = Path(self.tmp.name) / "maker"
        maker.write_text('#!/bin/sh\necho "maker $@"\n[ "$1" = refresh ] && exec "$REAL_MAKER" "$@"\nexit 0\n', encoding="utf-8")
        maker.chmod(0o755)
        self.maker = maker

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _build(self) -> str:
        done = subprocess.run(["task", "build", f"MAKER={self.maker}", "--", "w1"], cwd=self.root, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=True)
        return done.stdout

    def test_the_template_as_it_stands_builds(self) -> None:
        self.assertIn("maker build . w1", self._build())

    def test_a_line_added_to_after_build_runs_after_the_build_and_survives_a_refresh(self) -> None:
        own = self.root / PROJECT_TASKFILE
        own.write_text(own.read_text(encoding="utf-8").replace(
            "cmds: []", "cmds:\n      - 'echo project-check {{.CLI_ARGS}}'"), encoding="utf-8")
        said = self._build()
        self.assertLess(said.index("maker build . w1"), said.index("project-check w1"))

        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["refresh", str(self.root)]), 0)
        self.assertIn("project-check w1", self._build())


if __name__ == "__main__":
    unittest.main()
