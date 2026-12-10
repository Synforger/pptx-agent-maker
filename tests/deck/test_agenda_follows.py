"""When a page moves, the item an agenda lists for it moves with it.

`task test:unit` runs it.
"""

from __future__ import annotations

import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from pptx_agent_maker.deck.sections import followed  # noqa: E402
from pptx_agent_maker.project.files.manifest import Manifest  # noqa: E402
from pptx_agent_maker.project.files.reorder import with_items  # noqa: E402
from deck.test_sections import agenda, manifest_of, page  # noqa: E402

BUCKETS = [["Method", ["Data", "Model"]], ["Results", ["Quality", "Cost"]], ["Next", ["Plan", "Latency", "Risks"]]]


def deck(buckets=BUCKETS, *, extra=()):
    """cover 0 / chapter 1: 1, Data 2, Model 3 / chapter 2: 4, Quality 5, Cost 6 / chapter 3: 7, Plan 8, latency 9, Risks 10"""
    return manifest_of(
        page("Cover"),
        agenda("A", 1, buckets=buckets), page("Data"), page("Model"),
        agenda("A", 2, buckets=buckets), page("Quality"), page("Cost"),
        agenda("A", 3, buckets=buckets), page("Plan"), page("How long it takes", kicker="3-2 | Latency"),
        page("Risks"), *extra)


def items(manifest, source: int, target: int, at: int = 1) -> list[list[str]]:
    """The items of the agenda at `at` after the move, by name."""
    buckets = manifest.entries[at].data["buckets"]
    order = followed(manifest, source, target)[at].chapters
    return [[buckets[chapter][1][index] for chapter, index in listed] for listed in order]


class APageThatChangesChapter(unittest.TestCase):

    def test_a_page_of_chapter_3_moved_into_chapter_2_takes_its_item_to_the_same_place_among_the_pages(self) -> None:
        # 9 → 6: between Quality and Cost
        self.assertEqual([["Data", "Model"], ["Quality", "Latency", "Cost"], ["Plan", "Risks"]], items(deck(), 9, 6))

    def test_every_agenda_of_the_deck_is_changed_the_same_way(self) -> None:
        found = followed(deck(), 9, 6)
        self.assertEqual([1, 4, 7], sorted(found))
        self.assertEqual(1, len({order.chapters for order in found.values()}))

    def test_an_item_that_is_the_pages_title_moves_too(self) -> None:
        self.assertEqual([["Data", "Model"], ["Quality", "Cost", "Risks"], ["Plan", "Latency"]], items(deck(), 10, 7))

    def test_with_no_item_of_the_new_chapter_naming_a_page_it_goes_last(self) -> None:
        buckets = [["Method", ["Data", "Model"]], ["Results", ["Something else", "Another"]], BUCKETS[2]]
        self.assertEqual(["Something else", "Another", "Latency"], items(deck(buckets), 9, 5)[1])

    def test_a_page_no_item_names_moves_no_item(self) -> None:
        buckets = [BUCKETS[0], BUCKETS[1], ["Next", ["Plan", "Risks"]]]
        self.assertEqual({}, followed(deck(buckets), 9, 6))

    def test_an_item_a_page_left_behind_still_names_stays(self) -> None:
        manifest = deck(extra=[page("Latency")])
        self.assertEqual({}, followed(manifest, 9, 6))

    def test_a_page_moved_before_the_first_agenda_leaves_the_items_as_they_are(self) -> None:
        self.assertEqual({}, followed(deck(), 9, 1))

    def test_an_agenda_page_that_moves_changes_no_item(self) -> None:
        self.assertEqual({}, followed(deck(), 4, 9))


class APageThatStaysInItsChapter(unittest.TestCase):

    def test_the_items_take_the_order_of_the_pages(self) -> None:
        self.assertEqual(["Cost", "Quality"], items(deck(), 6, 5)[1])

    def test_an_item_that_names_no_page_keeps_its_place(self) -> None:
        buckets = [BUCKETS[0], ["Results", ["Quality", "In passing", "Cost"]], BUCKETS[2]]
        self.assertEqual(["Cost", "In passing", "Quality"], items(deck(buckets), 6, 5)[1])


class TheItemAnAgendaMarks(unittest.TestCase):

    def test_the_mark_follows_its_item_when_one_comes_in_above_it(self) -> None:
        manifest = manifest_of(
            agenda("A", 2, buckets=BUCKETS, highlight_item=2, look="cards"), page("Money"),
            agenda("A", 2, buckets=BUCKETS), page("Quality"),
            agenda("A", 3, buckets=BUCKETS), page("How long it takes", kicker="3-2 | Latency"))
        order = followed(manifest, 5, 3)[0]
        self.assertEqual(((2, 1), (1, 0), (1, 1)), order.chapters[1])
        self.assertEqual(3, order.highlight_item)

    def test_the_name_of_a_part_is_not_moved_with_one_page_of_it(self) -> None:
        manifest = manifest_of(
            agenda("A", 2, buckets=BUCKETS), agenda("A", 2, buckets=BUCKETS, highlight_item=2, look="cards"),
            page("Cost"), agenda("A", 3, buckets=BUCKETS), page("Plan"))
        self.assertEqual({}, followed(manifest, 2, 4))


#: two agendas, one written over several lines with comments and one on a line
WRITTEN = """specimen = "specimen.pptx"
out = "deck.pptx"

[[pages]]
kind = "declare"
type = "agenda"
highlight = 1
buckets = [
  ["Results ― what we saw", ["Quality", "Cost"]],   # measured
  ["Next", [
    "Plan",
    "Latency",   # asked for in review
  ]],
]

[[pages]]
kind = "declare"
type = "figure"
title = "Quality"

[[pages]]
kind = "declare"
type = "figure"
title = "Cost"

[[pages]]
kind = "declare"
type = "agenda"
highlight = 2
buckets = [["Results ― what we saw", ["Quality", "Cost"]], ["Next", ["Plan", "Latency"]]]

[[pages]]
kind = "declare"
type = "figure"
title = "Plan"

[[pages]]
kind = "declare"
type = "figure"
title = "How long it takes"
kicker = "2-2 | Latency"
"""


class WrittenBackIntoTheManifest(unittest.TestCase):

    def test_the_item_moves_in_every_agenda_and_the_rest_is_written_as_it_was(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "deck.toml"
            path.write_text(WRITTEN, encoding="utf-8")
            rewritten = with_items(WRITTEN, followed(Manifest.load(path), 5, 2))
        pages = tomllib.loads(rewritten)["pages"]
        expected = [["Results ― what we saw", ["Quality", "Latency", "Cost"]], ["Next", ["Plan"]]]
        self.assertEqual(expected, pages[0]["buckets"])
        self.assertEqual(expected, pages[3]["buckets"])
        self.assertIn('  ["Results ― what we saw", ["Quality", "Latency", "Cost"]],   # measured\n', rewritten)
        before, after = WRITTEN.split("[[pages]]"), rewritten.split("[[pages]]")
        self.assertEqual([before[n] for n in (0, 2, 3, 5, 6)], [after[n] for n in (0, 2, 3, 5, 6)])

    def test_an_item_that_goes_first_is_written_with_its_space(self) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "deck.toml"
            path.write_text(WRITTEN, encoding="utf-8")
            # 5 → 1: before Quality, so its item goes first in the chapter
            rewritten = with_items(WRITTEN, followed(Manifest.load(path), 5, 1))
        self.assertIn('["Results ― what we saw", ["Latency", "Quality", "Cost"]], ["Next", ["Plan"]]]', rewritten)
        self.assertIn('  ["Results ― what we saw", ["Latency", "Quality", "Cost"]],   # measured\n', rewritten)

    def test_an_install_without_tomlkit_says_so(self) -> None:
        with mock.patch.dict(sys.modules, {"tomlkit": None}), \
                self.assertRaisesRegex(ValueError, "this install has no tomlkit"):
            with_items(WRITTEN, {0: (((0, 0),), None)})

    def test_a_page_that_writes_no_buckets_of_its_own_is_left_alone(self) -> None:
        text = '[[pages]]\nkind = "recipe"\nrecipe = "agenda"\n'
        self.assertEqual(text, with_items(text, {0: (((0, 0),), None)}))


if __name__ == "__main__":
    unittest.main()
