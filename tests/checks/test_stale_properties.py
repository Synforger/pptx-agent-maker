"""`stale_properties`: red on a title or a slide count no page accounts for, quiet on a deck PowerPoint saved.

`task test:unit` runs it.
"""

from __future__ import annotations

#: written when a page of words in boxes alone could be built (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from pptx_agent_maker.checks import run_all, stopping  # noqa: E402
from pptx_agent_maker.checks.rules import stale_properties  # noqa: E402
from pptx_agent_maker.write import write_properties  # noqa: E402
from deck.test_built_properties import EXTENDED, VT, rewrite  # noqa: E402
from deck.test_deck import a_specimen, make_dot  # noqa: E402


def app_xml(slides: int, groups: list[tuple[str, list[str]]]) -> bytes:
    """`app.xml` as PowerPoint lays it out: a heading and a count for each group, then every name in one list."""
    pairs = "".join(f"<vt:variant><vt:lpstr>{heading}</vt:lpstr></vt:variant>"
                    f"<vt:variant><vt:i4>{len(names)}</vt:i4></vt:variant>" for heading, names in groups)
    listed = [name for _heading, names in groups for name in names]
    return (f'<Properties xmlns="{EXTENDED}" xmlns:vt="{VT}"><Slides>{slides}</Slides><HeadingPairs>'
            f'<vt:vector size="{2 * len(groups)}" baseType="variant">{pairs}</vt:vector></HeadingPairs>'
            f'<TitlesOfParts><vt:vector size="{len(listed)}" baseType="lpstr">'
            + "".join(f"<vt:lpstr>{name}</vt:lpstr>" for name in listed)
            + "</vt:vector></TitlesOfParts></Properties>").encode()


class StaleProperties(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        make_dot()
        self.deck = a_specimen(Path(self.tmp.name) / "deck.pptx", ["一枚目の 題", "二枚目"])
        write_properties(self.deck)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _said(self, app: bytes) -> list[str]:
        rewrite(self.deck, replaced={"docProps/app.xml": app})
        return [found.what for found in stale_properties.run(self.deck)]

    def test_a_deck_the_toolkit_wrote_is_quiet(self) -> None:
        self.assertEqual([], stale_properties.run(self.deck))

    def test_a_title_no_page_says_is_told_by_name_and_stops(self) -> None:
        said = self._said(app_xml(2, [("Slide Titles", ["一枚目の 題", "前の資料の題"])]))
        self.assertEqual(["前の資料の題"], said)
        self.assertEqual(["stale_properties"], [found.check for found in stopping(run_all(self.deck))
                                                if found.check == "stale_properties"])

    def test_a_count_that_is_not_the_decks_is_told(self) -> None:
        self.assertEqual(["docProps says 5 slides"], self._said(app_xml(5, [("Slide Titles", ["二枚目"])])))

    def test_a_deck_powerpoint_saved_is_quiet(self) -> None:
        """Fonts and themes are listed before the titles, an untitled page gets PowerPoint's words, spaces move."""
        app = app_xml(2, [("使用されているフォント", ["Arial", "游ゴシック"]), ("テーマ", ["Office テーマ"]),
                          ("スライド タイトル", ["一枚目の\n題", "PowerPoint プレゼンテーション"])])
        self.assertEqual([], self._said(app))
        self.assertEqual([], self._said(app_xml(2, [("Theme", ["Office Theme"]),
                                                    ("Slide Titles", ["PowerPoint Presentation", "二枚目"])])))

    def test_the_names_of_custom_shows_are_not_read_as_titles(self) -> None:
        with zipfile.ZipFile(self.deck) as archive:
            presentation = archive.read("ppt/presentation.xml")
        rewrite(self.deck, replaced={"ppt/presentation.xml": presentation.replace(
            b"<p:defaultTextStyle", b"<p:custShowLst/><p:defaultTextStyle")})
        self.assertEqual([], self._said(app_xml(2, [("Slide Titles", ["二枚目"]), ("Custom Shows", ["短い版"])])))

    def test_a_deck_without_the_list_is_quiet(self) -> None:
        self.assertEqual([], self._said(f'<Properties xmlns="{EXTENDED}"><Slides>9</Slides></Properties>'.encode()))
        rewrite(self.deck, replaced={"_rels/.rels": self._without_app()})
        self.assertEqual([], stale_properties.run(self.deck))

    def _without_app(self) -> bytes:
        with zipfile.ZipFile(self.deck) as archive:
            rels = archive.read("_rels/.rels")
        return rels.replace(b"/extended-properties", b"/something-else")

    def test_a_project_can_turn_it_off(self) -> None:
        rewrite(self.deck, replaced={"docProps/app.xml": app_xml(5, [("Slide Titles", [])])})
        self.assertEqual([], stale_properties.run(self.deck, {"stale_properties": False}))


if __name__ == "__main__":
    unittest.main()
