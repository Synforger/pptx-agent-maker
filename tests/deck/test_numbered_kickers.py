"""`kicker = "auto"` numbers the pages of each chapter from where they stand.

`task test:unit` runs it.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from pptx_agent_maker.project.files.manifest import Manifest, ManifestError  # noqa: E402

BUCKETS = '[["Method ― how it was measured", ["Data"]], ["Results", ["Cost"]]]'


def agenda(highlight: str = "") -> str:
    marked = f"highlight = {highlight}\n" if highlight else ""
    return f'[[pages]]\nkind = "declare"\ntype = "agenda"\ntitle = "Agenda"\n{marked}buckets = {BUCKETS}\n'


def page(title: str, kicker: str | None = None) -> str:
    said = "" if kicker is None else f'kicker = "{kicker}"\n'
    return f'[[pages]]\nkind = "declare"\ntype = "figure"\ntitle = "{title}"\n{said}'


COPIED = '[[pages]]\nkind = "copy"\npage = 1\n'


def kickers(*pages: str, setting: str = 'kicker = "auto"\n') -> list[str | None]:
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / "deck.toml"
        path.write_text(f'specimen = "specimen.pptx"\nout = "deck.pptx"\n{setting}\n' + "\n".join(pages),
                        encoding="utf-8")
        return [entry.data.get("kicker") for entry in Manifest.load(path).entries]


class NumberedFromWhereThePagesStand(unittest.TestCase):

    def test_a_page_of_a_chapter_is_numbered_by_chapter_and_place_and_named_by_the_chapter(self) -> None:
        self.assertEqual([None, "1-1 | Method", "1-2 | Method", None, "2-1 | Results"],
                         kickers(agenda("1"), page("a"), page("b"), agenda("2"), page("c")))

    def test_an_agenda_of_the_same_chapter_again_is_not_counted(self) -> None:
        self.assertEqual([None, "1-1 | Method", None, "1-2 | Method"],
                         kickers(agenda("1"), page("a"), agenda("1"), page("b")))

    def test_a_chapter_taken_up_again_goes_on_counting(self) -> None:
        found = kickers(agenda("1"), page("a"), agenda("2"), page("b"), agenda("1"), page("c"))
        self.assertEqual("1-2 | Method", found[-1])

    def test_a_kicker_a_page_writes_wins_and_the_page_is_still_counted(self) -> None:
        self.assertEqual([None, "mine", "", "1-3 | Method"],
                         kickers(agenda("1"), page("a", "mine"), page("b", ""), page("c")))

    def test_pages_outside_a_chapter_and_agendas_get_none(self) -> None:
        self.assertEqual([None, None, None], kickers(page("Cover"), agenda(), page("a")))

    def test_a_copied_page_is_counted_and_given_none(self) -> None:
        self.assertEqual([None, None, "1-2 | Method"], kickers(agenda("1"), COPIED, page("a")))

    def test_without_the_setting_no_kicker_is_made(self) -> None:
        self.assertEqual([None, None], kickers(agenda("1"), page("a"), setting=""))

    def test_another_value_is_refused(self) -> None:
        with self.assertRaisesRegex(ManifestError, 'kicker = "auto"'):
            kickers(agenda("1"), setting='kicker = "numbers"\n')


if __name__ == "__main__":
    unittest.main()
