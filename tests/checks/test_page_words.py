"""The small words of a page: a card that runs long, notes piled up, and two kinds of comma in a deck."""

from __future__ import annotations

#: its pages are words alone, so the rule of figures is lifted (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True

import contextlib
import io
import unittest

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from checks.laid_project import Project, cells, page  # noqa: E402

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker.checks import CHECKS, DECLARED  # noqa: E402
from pptx_agent_maker.checks.declared import long_card, many_notes  # noqa: E402
from pptx_agent_maker.checks.rules import mixed_marks  # noqa: E402

LONG = "これは長い本文で、幅の狭い箱では何行にも折り返し、読み手が図を見ながら拾えない長さになる文です。" * 2
CARD = f'{{ card = {{ heading = "A", body = "{LONG}" }} }}'
NOTE = "これは絵の下に置いた、文になっている注です。"


def pictured(footer: str, *captions: str) -> str:
    written = [f'{{ figure = "wide.png", caption = "{caption}" }}' for caption in captions]
    return page(cells(*written) + f'\nfooter = "{footer}"')


class Words(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.project = Project()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.project.close()

    def test_they_run_with_the_other_checks(self) -> None:
        self.assertIn(long_card, DECLARED)
        self.assertIn(many_notes, DECLARED)
        self.assertIn(mixed_marks, CHECKS)

    def test_a_body_over_the_lines_of_its_box_is_told_and_the_same_words_in_a_wide_box_are_not(self) -> None:
        narrow = self.project.said(long_card, page(cells(CARD, CARD, CARD, CARD)))
        self.assertEqual([1], [number for number, _why in narrow])
        self.assertIn("4 cards with a body over 4 lines", narrow[0][1])
        self.assertEqual([], self.project.said(long_card, page(cells(CARD))))

    def test_the_project_sets_the_lines_or_switches_it_off(self) -> None:
        pages = page(cells(CARD))
        self.assertEqual(1, len(self.project.said(long_card, pages, {"long_card": 1})))
        self.assertEqual([], self.project.said(long_card, page(cells(CARD, CARD, CARD, CARD)), {"long_card": False}))
        with self.assertRaises(ValueError):
            self.project.said(long_card, pages, {"long_card": 0})

    def test_a_footer_beside_two_notes_under_pictures_is_told_and_beside_names_is_not(self) -> None:
        found = self.project.said(many_notes, pictured("出所: 調査", NOTE, NOTE))
        self.assertIn("2 more notes", found[0][1])
        self.assertEqual([], self.project.said(many_notes, pictured("出所: 調査", "入力", "正解")))
        self.assertEqual([], self.project.said(many_notes, pictured("出所: 調査", NOTE, "正解")))

    def test_a_footer_over_two_lines_is_told(self) -> None:
        self.assertIn("lines", self.project.said(many_notes, pictured("出所: " + LONG * 3, "入力"))[0][1])
        self.assertEqual([], self.project.said(many_notes, pictured("出所: 調査", "入力"), {}))
        self.assertEqual([], self.project.said(many_notes, pictured("出所: " + LONG * 3, "入力"), {"many_notes": False}))


class Marks(unittest.TestCase):
    def setUp(self) -> None:
        self.project = Project()

    def tearDown(self) -> None:
        self.project.close()

    def deck(self, *words: str):
        pages = "".join(page(cells(f'{{ text = "{each}" }}')) for each in words)
        self.project.write(pages)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(0, main(["build", str(self.project.root), "deck", "--skip-checks"]))
        return self.project.root / "deck.pptx"

    def test_two_kinds_of_comma_are_told_once_with_the_pages_of_the_rarer_one(self) -> None:
        deck = self.deck("入力は、画像、音声。", "出力は、表。", "次に，確かめる。")
        found = mixed_marks.run(deck)
        self.assertEqual([0], [each.page for each in found])
        self.assertIn("「，」 stands on page 3", found[0].why)
        self.assertEqual([], mixed_marks.run(deck, {"mixed_marks": False}))

    def test_one_kind_through_a_deck_and_a_comma_in_a_number_are_not_told(self) -> None:
        self.assertEqual([], mixed_marks.run(self.deck("件数は 1，200 件，残り 3．5 割。", "次に，確かめる。")))


if __name__ == "__main__":
    unittest.main()
