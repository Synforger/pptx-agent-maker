"""The pages a person asked to change, laid against the pages that changed."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "preview" / "src"))

from pptx_agent_maker.compare import PageDifference, parse_page_numbers, render_asked, sort_by_asked  # noqa: E402

SIZE = (100, 50)


def compared(number: int, differing: int = 0) -> PageDifference:
    return PageDifference(number, SIZE, SIZE, differing)


class ReadingThePagesAskedFor(unittest.TestCase):

    def test_numbers_and_ranges_are_read_once_each_in_order(self) -> None:
        self.assertEqual(parse_page_numbers("7, 3,5-7"), (3, 5, 6, 7))

    def test_what_cannot_be_read_stops_instead_of_being_skipped(self) -> None:
        for text in ("", "3,", "p3", "7-5", "3 5"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_page_numbers(text)


class SortingThePages(unittest.TestCase):

    def test_the_three_groups_are_told_apart(self) -> None:
        asked = sort_by_asked([compared(1), compared(2, 9), compared(3), compared(4, 1)], (2, 3))
        self.assertEqual((asked.changed_as_asked, asked.asked_but_unchanged, asked.changed_unasked), ((2,), (3,), (4,)))
        self.assertFalse(asked.is_met)

    def test_it_is_met_only_when_the_pages_asked_for_and_no_other_changed(self) -> None:
        self.assertTrue(sort_by_asked([compared(1), compared(2, 9)], (2,)).is_met)
        self.assertFalse(sort_by_asked([compared(1, 9), compared(2, 9)], (2,)).is_met)
        self.assertFalse(sort_by_asked([compared(1), compared(2, 9)], (1, 2)).is_met)

    def test_a_number_is_the_one_printed_on_the_page(self) -> None:
        asked = sort_by_asked([compared(1), compared(2), compared(3, 9)], (2,), first_number=0)
        self.assertTrue(asked.is_met)
        self.assertIn("asked for and changed: 3 (printed 2)", render_asked(asked, 0))

    def test_a_number_no_page_prints_stops(self) -> None:
        with self.assertRaisesRegex(ValueError, "neither deck has a page 2: the printed numbers run from 0 to 1"):
            sort_by_asked([compared(1), compared(2, 9)], (2,), first_number=0)


class SayingWhatWasFound(unittest.TestCase):

    def test_an_empty_group_is_written_as_none(self) -> None:
        self.assertEqual(render_asked(sort_by_asked([compared(1), compared(2, 9)], (2,))).splitlines(),
                         ["asked for and changed: 2", "asked for but not changed: none",
                          "changed without being asked for: none"])

    def test_decks_of_different_lengths_are_said_to_be_laid_over_neighbours(self) -> None:
        asked = sort_by_asked([compared(1), compared(2, 9), PageDifference(3, None, SIZE)], (2,))
        self.assertIn("do not have the same number of pages", render_asked(asked))
        self.assertEqual(asked.changed_unasked, (3,))


if __name__ == "__main__":
    unittest.main()
