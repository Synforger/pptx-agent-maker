"""The project template ships with real files, and they are the toolkit's own look.

⚠ **プロジェクトテンプレートが pptx を 1 枚も持たない間は、`init` した直後の案件で最初に出るのが
「テンプレートが無い」だった。**プロジェクトテンプレートは「写せば動く」ところまでを持つ。

⚠ **見本は `layout/tokens/` から焼いた派生物**なので、色や書体を変えて焼き直しを
忘れると、複製した頁 (= 見本の見た目) と型で組んだ頁 (= tokens の見た目) が割れる。
ここがその番人で、鳴ったら `task specimen` を実行する。
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

import pptx_agent_maker  # noqa: E402
from pptx_agent_maker.deck.build import build  # noqa: E402
from pptx_agent_maker.project.commands.scaffold import TEMPLATE as INSTALLED  # noqa: E402
from pptx_agent_maker.layout.tokens import DEFAULT  # noqa: E402
from pptx_agent_maker.project import Workspace, create  # noqa: E402
from pptx_agent_maker.project.files.manifest import Manifest  # noqa: E402
from pptx_agent_maker.project.files.state_folder import STATE  # noqa: E402

TEMPLATE = REPO / "src" / "pptx_agent_maker" / "templates" / "project"
SPECIMEN = TEMPLATE / "specimen.pptx"
TASKFILE = TEMPLATE / "Taskfile.yml"
CLI = REPO / "src" / "pptx_agent_maker" / "__main__.py"


def _baker():
    """The script that bakes the template's files (= not importable as a package)."""
    spec = importlib.util.spec_from_file_location("baker", REPO / "scripts" / "generate" / "bake-template.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TemplateFilesTest(unittest.TestCase):
    def test_the_template_travels_inside_the_toolkit(self) -> None:
        """⚠ **repo の木に置いていた間、入れたツールにはプロジェクトテンプレートが無かった** ― `init` が
        FileNotFoundError で落ち、repo から動かしたときだけ動いていた。package の中に
        在ることと、配る宣言があることの両方を見る。
        """
        package = Path(pptx_agent_maker.__file__).resolve().parent
        self.assertEqual(INSTALLED, TEMPLATE, "the scaffold reads a different template")
        self.assertIn(package, INSTALLED.parents, "the template is outside the package")
        declared = [line for line in (REPO / "pyproject.toml").read_text(encoding="utf-8").splitlines()
                    if "templates/project" in line]
        self.assertTrue(declared,
                        "the template is not declared as package data, so a wheel drops it")
        # ⚠ 点で始まる folder は `**/*` に拾われない (= wheel を作って確かめた)
        self.assertTrue(any("templates/project/.claude" in line for line in declared),
                        "the skill is not declared as package data, so a wheel drops it")

    def test_the_template_carries_its_specimen(self) -> None:
        self.assertTrue(SPECIMEN.is_file(), f"{SPECIMEN} is missing — run task specimen")

    def test_the_template_carries_the_picture_its_example_points_at(self) -> None:
        manifest = (TEMPLATE / "example.toml").read_text(encoding="utf-8")
        for name in re.findall(r'figure = "([^"]+)"', manifest):
            self.assertTrue((TEMPLATE / "assets" / "example" / name).is_file(), name)

    def test_the_specimen_has_a_cover_to_copy(self) -> None:
        with zipfile.ZipFile(SPECIMEN) as archive:
            pages = [n for n in archive.namelist()
                     if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
        self.assertEqual(len(pages), 1, "the specimen is one cover, nothing else")

    def test_the_specimen_says_it_is_the_shape_it_is(self) -> None:
        """⚠ 寸法を変えても紙の種類の申告は既定のまま残る (= PowerPoint が別の寸法を言う)。"""
        with zipfile.ZipFile(SPECIMEN) as archive:
            presentation = archive.read("ppt/presentation.xml").decode("utf-8")
        self.assertIn(f'cx="{DEFAULT.slide.width}"', presentation)
        self.assertIn('type="screen16x9"', presentation)


class TheProjectCanCallTheToolkitTest(unittest.TestCase):
    """⚠ **案件の folder はそれ自体で完結していないといけない。**

    ツールは folder の中に入らないので、入っていなければ「どの python に入っているか」を
    人が覚えている必要があった。`Taskfile.yml` がその口で、ここはそれがツールの動詞と
    食い違っていないかを見る (= CLI 側の名前を変えたら鳴る)。
    """

    @staticmethod
    def _verbs(text: str, pattern: str) -> set[str]:
        return set(re.findall(pattern, text))

    def test_the_template_carries_the_entry_point(self) -> None:
        self.assertTrue(TASKFILE.is_file(), "a project with no Taskfile cannot be used on its own")

    def test_every_command_of_the_toolkit_has_a_task(self) -> None:
        """`init` だけは案件が在る前の動詞なので、案件の口には無い。"""
        toolkit = self._verbs(CLI.read_text(encoding="utf-8"), r'add_parser\("(\w+)"')
        # ⚠ 呼び出しの行だけを見る (= ツールの名前は説明の文にも出てくる)。
        tasks = self._verbs(TASKFILE.read_text(encoding="utf-8"),
                            r"- '\{\{\.MAKER\}\} (\w+)")
        self.assertEqual(tasks, toolkit - {"init"})

    def test_the_toolkit_is_named_rather_than_run_as_a_module(self) -> None:
        """⚠ `python -m ...` で書くと、どの python かを案件が知る必要が出る。"""
        self.assertNotIn("python3 -m", TASKFILE.read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("task"), "needs the task runner")
    def test_what_frames_prints_reads_as_json_as_it_stands(self) -> None:
        """⚠ task は既定で命令の行を stderr に先に出す。端末や 2>&1 で受けると、JSON の前に 1 行が混ざって読めない。"""
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            shutil.copy2(TASKFILE, folder / "Taskfile.yml")
            shutil.copy2(TASKFILE.with_name("Taskfile.project.yml"), folder / "Taskfile.project.yml")
            maker = folder / "maker"
            maker.write_text('#!/bin/sh\necho \'{"w1": [1, 2]}\'\n', encoding="utf-8")
            maker.chmod(0o755)
            done = subprocess.run(["task", "frames", f"MAKER={maker}"], cwd=folder, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, check=True)
        self.assertEqual({"w1": [1, 2]}, json.loads(done.stdout))

    def test_a_missing_toolkit_is_said_plainly(self) -> None:
        text = TASKFILE.read_text(encoding="utf-8")
        self.assertIn("preconditions", text, "a missing toolkit should stop with a sentence")
        self.assertIn("not on PATH", text)


class TheSpecimenMatchesTheTokensTest(unittest.TestCase):
    """焼き直し忘れを止める ― 見本の見た目とツールの見た目は同じ 1 枚から来る。"""

    def setUp(self) -> None:
        with zipfile.ZipFile(SPECIMEN) as archive:
            self.theme = archive.read("ppt/theme/theme1.xml").decode("utf-8")

    def test_every_colour_in_the_master_comes_from_the_palette(self) -> None:
        """⚠ 一致は辞書どうしで見る (= 落ちたときテーマ全文が出ると誰も読まない)。"""
        scheme = re.search(r"<a:clrScheme.*?</a:clrScheme>", self.theme, re.S)
        self.assertIsNotNone(scheme, "the specimen has no colour scheme")
        found = dict(re.findall(r'<a:(\w+)><a:srgbClr val="([0-9A-F]{6})"/></a:\1>',
                                scheme.group(0)))
        self.assertEqual(found, {slot: getattr(DEFAULT.palette, name)
                                 for slot, name in _baker().SCHEME},
                         "the specimen drifted from layout/tokens/ — run task specimen")

    def test_reading_a_look_back_uses_the_same_table_that_wrote_it(self) -> None:
        """⚠ 焼く側と読む側で対応が割れると、テンプレートを差し替えたとき色が入れ替わる。"""
        from pptx_agent_maker.deck._internal.look import SLOTS

        written = dict(_baker().SCHEME)
        for slot, name in SLOTS:
            with self.subTest(slot=slot):
                self.assertEqual(written.get(slot), name,
                                 f"{slot} is written as one colour and read back as another")

    def test_the_master_is_set_in_the_toolkits_typeface(self) -> None:
        families = set(re.findall(r'<a:latin typeface="([^"]*)"', self.theme))
        self.assertEqual(families, {DEFAULT.type.family}, "run task specimen")


class TheSpecimenIsWhatTheBakerMakesTodayTest(unittest.TestCase):
    """⚠ **焼く層を直しても、配る見本は焼き直すまで古いまま。**図形がテーマの図形のスタイルを引かなく
    なった後も、見本の表紙の帯だけはそれを引き続け、表紙を複製した頁にだけ、LibreOffice で焼いた絵に
    影が出ていた。色と書体の番人 (= 上の class) は、頁の書き方の違いを見ていない。
    """

    COVER = "ppt/slides/slide1.xml"

    def test_the_cover_is_written_the_way_a_page_is_written_today(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            baked = _baker().make(Path(scratch) / "specimen.pptx")
            with zipfile.ZipFile(baked) as archive:
                today = archive.read(self.COVER).decode("utf-8")
        with zipfile.ZipFile(SPECIMEN) as archive:
            shipped = archive.read(self.COVER).decode("utf-8")
        self.assertEqual(today.replace("><", ">\n<"), shipped.replace("><", ">\n<"),
                         "the specimen was baked before the page writer last changed — run task specimen")

    def test_no_shape_of_the_cover_leans_on_the_themes_shape_style(self) -> None:
        with zipfile.ZipFile(SPECIMEN) as archive:
            self.assertNotIn("<p:style>", archive.read(self.COVER).decode("utf-8"), "run task specimen")


class TheTemplateBuildsTest(unittest.TestCase):
    """⚠ **init した直後に 1 本焼けること** ― プロジェクトテンプレートが本当に完結しているかはこれで決まる。"""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "a-project"
        create(self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_the_example_builds_straight_out_of_init(self) -> None:
        workspace = Workspace.load(self.root)
        manifest = Manifest.load(workspace.manifest("example"))
        built = build(workspace, manifest)
        self.assertTrue(built.is_file())
        with zipfile.ZipFile(built) as archive:
            pages = [n for n in archive.namelist()
                     if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
        self.assertEqual(len(pages), len(manifest.entries))

    def test_the_example_builds_whatever_the_deck_is_for(self) -> None:
        """⚠ **見本は、読ませる資料の大きさでしか焼けなかった。**映す資料 (= `use = "present"`) を宣言した
        案件では、1 頁に全部の帯と付属を載せた見本の頁が収まらず、「init した直後に 1 本焼ける」 が
        そこでだけ成り立たなかった。題だけを上書きした案件 (= 帯は低く、字は大きい) でも同じ。
        """
        import contextlib
        import io
        from pptx_agent_maker.__main__ import main

        settings = self.root / "workspace.toml"
        plain = settings.read_text(encoding="utf-8")
        looks = {"read": '[theme]\nuse = "read"\n',
                 "present": '[theme]\nuse = "present"\n',
                 "present, the title at the reading size": '[theme]\nuse = "present"\n\n[theme.type]\ntitle = 24\n',
                 "read, everything a size up": "[theme.type]\nheading = 18\nbody = 14\ncaption = 12\n"}
        for name, look in looks.items():
            with self.subTest(name):
                settings.write_text(plain + "\n" + look, encoding="utf-8")
                (self.root / "example.pptx").unlink(missing_ok=True)
                said = io.StringIO()
                with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                    code = main(["build", str(self.root), "example"])
                self.assertEqual(0, code, said.getvalue())
                self.assertNotIn("FAIL", said.getvalue())

    def test_a_template_with_words_of_its_own_to_swap_brings_its_own_example(self) -> None:
        """⚠ **同梱の見本は、道具付属の見本の置き字と検査の語に合わせて書いてある。**別の見本と、その検査の語
        (= `stale_words`) を対で渡された案件では、道具の見本が検査の語を含む文をそのまま載せ、建てた直後の
        1 本が検査で止まった。置き字と検査の語を知っているのは見本の持ち主なので、見本の folder が自分の
        `example.toml` を持てば、それを配る。
        """
        import contextlib
        import io
        import shutil
        from pptx_agent_maker.__main__ import main

        def built(shelf: Path, name: str) -> tuple[int, str]:
            root = Path(self.tmp.name) / name
            create(root, specimen=shelf)
            said = io.StringIO()
            with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                code = main(["build", str(root), "example"])
            return code, said.getvalue()

        shelf = Path(self.tmp.name) / "house-style"
        shelf.mkdir()
        shutil.copy(INSTALLED / "specimen.pptx", shelf / "specimen.pptx")
        # この見本の持ち主は、道具の見本の頁の案内の文を「差し替え忘れ」として検査に掛ける
        (shelf / "workspace.toml").write_text(
            'root = "."\n\n[paths]\nassets = "assets"\n\n[checks]\n'
            'stale_words = ["案件名", "第 N 回", "図の読み方を 1 行"]\n', encoding="utf-8")

        code, said = built(shelf, "with-the-toolkits-example")
        self.assertNotEqual(0, code, "the fixture no longer shows the failure it was written for")
        self.assertIn("unreplaced", said)

        (shelf / "example.toml").write_text(
            'specimen = "specimen.pptx"\nout = "example.pptx"\n\n'
            '[[pages]]\nkind = "copy"\npage = 1\n'
            'replace = [["案件名", "見本の案件"], ["第 N 回 進捗報告", "第 1 回 進捗報告"]]\n\n'
            '[[pages]]\nkind = "declare"\ntype = "agenda"\ntitle = "目次"\nbuckets = [["見本", ["1 頁"]]]\nhighlight = 1\n\n'
            '[[pages]]\nkind = "declare"\ntype = "figure"\ntitle = "この見本に合わせた 1 頁"\n'
            'figure = "example.png"\ncaption = "この絵が示すこと"\nfooter = "出所 (= 見本)"\n',
            encoding="utf-8")
        code, said = built(shelf, "with-its-own-example")
        self.assertEqual(0, code, said)
        self.assertNotIn("FAIL", said)

    def test_the_example_shows_every_band_and_every_extra_somewhere(self) -> None:
        """見本は書き方の見本でもある。頁を分けても、枠の帯と付属は全部どこかの頁に出ている。"""
        workspace = Workspace.load(self.root)
        written = {key for entry in Manifest.load(workspace.manifest("example")).entries for key in entry.data}
        for key in ("kicker", "title", "condition", "conclusion", "footer", "cards", "table", "note", "caption"):
            self.assertIn(key, written)

    def test_the_example_opens_in_a_strict_reader(self) -> None:
        """⚠ **頁の数が合っても、開けるとは限らない。**テンプレートは絵を 1 枚も持たないので
        png の種類の登録が無く、見本の絵を持ち込んだデッキが開けなかった (= 頁は数えていたが、
        開いてはいなかった)。python-pptx は種類の無い部品を拒むので、ここで開いて確かめる。
        """
        from pptx import Presentation
        from pptx_agent_maker.checks.rules import untyped_parts

        workspace = Workspace.load(self.root)
        manifest = Manifest.load(workspace.manifest("example"))
        built = build(workspace, manifest)
        self.assertEqual(untyped_parts.run(built), [])
        self.assertEqual(len(Presentation(str(built)).slides), len(manifest.entries))

    def test_a_built_deck_does_not_name_the_material_it_was_made_from(self) -> None:
        """⚠ 絵の代替テキストに素材の file 名が入っていた (= 開けば先方に読める)。"""
        workspace = Workspace.load(self.root)
        built = build(workspace, Manifest.load(workspace.manifest("example")))
        with zipfile.ZipFile(built) as archive:
            xml = "".join(archive.read(n).decode("utf-8") for n in archive.namelist()
                          if n.startswith("ppt/slides/slide") and n.endswith(".xml"))
        self.assertIn("<p:pic>", xml)
        self.assertNotIn("example.png", xml)

    def test_the_project_carries_the_skill_that_says_how_to_build_it(self) -> None:
        """⚠ **手順書が repo にしか無いと、案件で起動したエージェントは組み方を知らない。**"""
        skill = self.root / ".claude" / "skills" / "deck" / "SKILL.md"
        self.assertTrue(skill.is_file(), "init did not lay the skill down in the project")
        self.assertIn("name: deck", skill.read_text(encoding="utf-8"))

    def test_the_skill_names_only_types_the_toolkit_has_and_every_one_of_them(self) -> None:
        """⚠ **「作りたい頁 → 型」の表は手で書いた対応。**型を足して表に書かなければ、その型は誰にも
        選ばれず、型の名前を変えて表を直さなければ、無い型へ案内する。"""
        from pptx_agent_maker.layout import types

        craft = (self.root / ".claude" / "skills" / "deck" / "craft.md").read_text(encoding="utf-8")
        table = craft.split("## 何の頁を、どの型で組むか")[1]
        named = set(re.findall(r"^\| [^|]+ \| `(\w+)` \|", table, re.M))
        self.assertEqual(set(types.names()), named)
        skill = (self.root / ".claude" / "skills" / "deck" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("craft.md", skill)

    def test_the_project_is_laid_down_with_its_own_entry_point(self) -> None:
        self.assertTrue((self.root / "Taskfile.yml").is_file())

    def test_the_toolkit_keeps_its_own_state_out_of_the_project(self) -> None:
        """⚠ **直下に並ぶのは案件の持ち物だけ** ― マニフェスト、焼いたデッキ、素材、
        テンプレート、設定、口。ツールが覚えておきたいものは 1 つの folder に畳む。
        """
        workspace = Workspace.load(self.root)
        build(workspace, Manifest.load(workspace.manifest("example")))
        theirs = {"_README.md", "Taskfile.yml", "Taskfile.project.yml", "workspace.toml", "specimen.pptx", "recipes.toml",
                  "example.toml", "example.pptx", "assets", ".claude"}
        self.assertEqual({p.name for p in self.root.iterdir()} - theirs,
                         {STATE},
                         "the toolkit left something of its own beside the project's files")

    def test_the_specimen_is_not_offered_as_a_deck_to_look_at(self) -> None:
        """⚠ テンプレートは焼いた成果ではない (= 一覧に出すと中身の無い頁が 1 本増える)。"""
        from pptx_agent_maker.__main__ import _specimens

        self.assertEqual(_specimens(Workspace.load(self.root)), {"specimen"})

    def test_the_cover_is_reworded_by_the_example(self) -> None:
        workspace = Workspace.load(self.root)
        built = build(workspace, Manifest.load(workspace.manifest("example")))
        with zipfile.ZipFile(built) as archive:
            words = "".join(
                archive.read(n).decode("utf-8") for n in archive.namelist()
                if n.startswith("ppt/slides/slide") and n.endswith(".xml")
            )
        self.assertNotIn(_baker().TITLE, words, "the specimen's own words survived")


if __name__ == "__main__":
    unittest.main()
