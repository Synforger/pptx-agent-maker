"""A project made once for a test module, and what a check says of the pages a test writes into it.

呼ぶのは、頁を組んでから見る検査の試験 (= `test_page_*.py`)。案件は一時の置き場に建て、絵は見本の集まりから写す。
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from pptx_agent_maker.deck.build import theme_of  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from pptx_agent_maker.project.files.manifest import Manifest  # noqa: E402
from pptx_agent_maker.project.files.workspace import Workspace  # noqa: E402
from support.templates import a_template  # noqa: E402


class Project:
    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "project"
        create(self.root, specimen=a_template(Path(self.tmp.name) / "t.pptx"))
        shutil.copytree(REPO / "tests" / "corpus" / "assets", self.root / "assets", dirs_exist_ok=True)

    def close(self) -> None:
        self.tmp.cleanup()

    def write(self, pages: str) -> Path:
        path = self.root / "deck.toml"
        path.write_text(f'specimen = "specimen.pptx"\nout = "deck.pptx"\n{pages}', encoding="utf-8")
        return path

    def said(self, check, pages: str, config: dict | None = None) -> list[tuple[int, str]]:
        """(page, why) of each hit of a check of the manifest over these pages."""
        manifest = Manifest.load(self.write(pages))
        theme = theme_of(Workspace.load(self.root), manifest)
        return [(found.page, found.why) for found in check.run(manifest, theme, config or {})]


def page(body: str, *, kind: str = "compose", title: str = "A page") -> str:
    return f'[[pages]]\nkind = "declare"\ntype = "{kind}"\ntitle = "{title}"\n{body}\n'


def cells(*written: str) -> str:
    """The body of a `compose` page: one row of these cells, each written as an inline table."""
    return "rows = [ { cells = [ " + ", ".join(written) + " ] } ]"


def rows(*written: str) -> str:
    """The body of a `compose` page: these rows, each written as the cells of one."""
    return "rows = [ " + ", ".join(f"{{ cells = [ {row} ] }}" for row in written) + " ]"
