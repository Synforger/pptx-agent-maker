"""An agenda page that says only `appendix = true` is the deck's agenda with its last chapter marked, and the
other agendas keep that chapter to their list.

`task test:unit` runs it.
"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker.deck.sections import sections  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from pptx_agent_maker.project.files.manifest import Manifest, ManifestError  # noqa: E402

BUCKETS = [["Method", ["Data"]], ["Results", ["Cost"]], ["Appendix", ["Tables"]]]
WRITTEN = '[["Method", ["Data"]], ["Results", ["Cost"]], ["Appendix", ["Tables"]]]'

OVERVIEW = f'[[pages]]\nkind = "declare"\ntype = "agenda"\ntitle = "Overview"\nlook = "cards"\nbuckets = {WRITTEN}\n'
FIRST = (f'[[pages]]\nkind = "declare"\ntype = "agenda"\ntitle = "Agenda"\nlook = "cards"\nlist_marks = "numbers"\n'
         f'highlight = 1\nbuckets = {WRITTEN}\n')
APPENDIX = '[[pages]]\nkind = "declare"\ntype = "agenda"\nappendix = true\n'


def loaded(*pages: str) -> Manifest:
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "deck.toml"
        path.write_text('specimen = "specimen.pptx"\nout = "deck.pptx"\n\n' + "\n".join(pages), encoding="utf-8")
        return Manifest.load(path)


class TheAppendixAgenda(unittest.TestCase):

    def test_it_takes_the_first_agenda_of_one_chapter_and_marks_the_last_chapter(self) -> None:
        data = loaded(OVERVIEW, FIRST, APPENDIX).entries[2].data
        self.assertEqual(BUCKETS, data["buckets"])
        self.assertEqual(("cards", "numbers", "Agenda", 3),
                         (data["look"], data["list_marks"], data["title"], data["highlight"]))
        self.assertNotIn("highlight_item", data)

    def test_what_the_page_writes_for_itself_stays(self) -> None:
        data = loaded(FIRST, APPENDIX + 'title = "Back matter"\n').entries[1].data
        self.assertEqual("Back matter", data["title"])

    def test_it_opens_the_section_of_the_appendix(self) -> None:
        self.assertEqual(["Method", "Appendix"], [section.name for section in sections(loaded(FIRST, APPENDIX))])

    def test_every_other_agenda_keeps_the_appendix_to_its_list(self) -> None:
        # 付録の目次は付録のカードを光らせるので、付録を一覧にだけ出すのはほかの目次だけ
        manifest = loaded(OVERVIEW, FIRST, APPENDIX)
        self.assertEqual([[3], [3], None], [entry.data.get("list_only") for entry in manifest.entries])

    def test_an_agenda_that_writes_its_own_list_only_keeps_it(self) -> None:
        manifest = loaded(FIRST + "list_only = [2]\n", APPENDIX)
        self.assertEqual([2], manifest.entries[0].data["list_only"])

    def test_an_agenda_drawn_as_boxes_is_given_no_list_only(self) -> None:
        manifest = loaded(FIRST.replace('look = "cards"\nlist_marks = "numbers"\n', ""), APPENDIX)
        self.assertEqual([None, None], [entry.data.get("list_only") for entry in manifest.entries])

    def test_a_deck_with_no_appendix_agenda_is_left_as_written(self) -> None:
        self.assertNotIn("list_only", loaded(FIRST).entries[0].data)

    def test_with_no_agenda_to_take_after_it_is_refused(self) -> None:
        with self.assertRaisesRegex(ManifestError, "appendix"):
            loaded(OVERVIEW, APPENDIX)

    def test_a_highlight_of_its_own_is_refused(self) -> None:
        with self.assertRaisesRegex(ManifestError, "appendix"):
            loaded(FIRST, APPENDIX + "highlight = 1\n")

    def test_the_deck_builds_and_passes_its_checks(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch) / "project"
            create(root)
            (root / "deck.toml").write_text(
                'specimen = "specimen.pptx"\nout = "deck.pptx"\n\n' + "\n".join([FIRST, APPENDIX]), encoding="utf-8")
            said = io.StringIO()
            with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                code = main(["build", str(root), "deck"])
        self.assertEqual(0, code, said.getvalue())


if __name__ == "__main__":
    unittest.main()
