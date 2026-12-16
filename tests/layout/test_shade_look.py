"""`[theme] shade_look = "ink"` makes the steps of a shaded cell ones the body colour reads on, and `"accent"` leaves them as they were.

表のマス `{ text, shade }` の地は、既定 (= `accent`) では差し色を 0〜4 / 4 に薄めた色で、濃い段の字は紙の色になる。
`ink` では、いちばん濃い段を「本文の色の字が下限 (= 4.5) に届く、いちばん大きい差し色の割合」にして、字はどの段でも
本文の色のまま置く。
"""

from __future__ import annotations

#: written when a page of words in boxes alone could be built (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True


import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from support.pages import build  # noqa: E402

from pptx_agent_maker import DEFAULT, checks  # noqa: E402
from pptx_agent_maker.layout.tokens import READABLE, Palette, ThemeError, contrast, theme_from  # noqa: E402

ACCENT = "0092D1"
#: 本文の色 3 通り (= 黒に近い物から、うすい灰まで)
INKS = ("1A1A1A", "333333", "595959")
LEVELS = range(Palette.SHADES + 1)
TABLE = [["段", "値"], *[[str(level), {"text": f"{level * 25}%", "shade": level}] for level in LEVELS]]


def theme_of(ink: str, look: str | None):
    settings = {"palette": {"accent": ACCENT, "ink": ink}}
    if look is not None:
        settings["shade_look"] = look
    return theme_from(settings)


class TheSteps(unittest.TestCase):
    def test_the_words_stay_the_body_colour_and_read_on_every_step(self) -> None:
        for ink in INKS:
            palette = theme_of(ink, "ink").palette
            for level in LEVELS:
                with self.subTest(ink=ink, level=level):
                    ground = palette.shade(level, "ink")
                    self.assertEqual(ink, palette.shade_words(ground, "ink", 12.0, False))
                    self.assertGreaterEqual(contrast(ground, ink), READABLE)

    def test_the_paper_is_the_first_step_and_no_two_steps_are_one_colour(self) -> None:
        for ink in INKS:
            palette = theme_of(ink, "ink").palette
            grounds = [palette.shade(level, "ink") for level in LEVELS]
            with self.subTest(ink=ink):
                self.assertEqual(palette.paper, grounds[0])
                for near, far in zip(grounds, grounds[1:]):
                    self.assertNotEqual(near, far)
                self.assertEqual(sorted(grounds, key=lambda colour: contrast(colour, palette.paper)),
                                 grounds, "each step is further from the paper than the one before")

    def test_the_deepest_step_is_the_biggest_share_the_words_still_read_on(self) -> None:
        """One more part of the accent would put the words under the floor (= or the step is the accent itself)."""
        for ink in INKS:
            palette = theme_of(ink, "ink").palette
            deepest = palette.shade(Palette.SHADES, "ink")
            with self.subTest(ink=ink):
                self.assertGreaterEqual(contrast(deepest, ink), READABLE)
                top = palette.shade_top("ink")
                self.assertEqual(palette.thinned(top), deepest)
                if top < 1:
                    self.assertLess(contrast(palette.thinned(top + 1 / Palette.STEPS), ink), READABLE)

    def test_an_ink_the_accent_cannot_darken_past_the_floor_reaches_the_accent_itself(self) -> None:
        light = Palette(accent="E8F0FA", ink="000000")
        self.assertEqual(light.accent, light.shade(Palette.SHADES, "ink"))

    def test_black_words_read_on_the_whole_accent(self) -> None:
        palette = theme_of("000000", "ink").palette
        self.assertEqual(ACCENT, palette.shade(Palette.SHADES, "ink"))
        self.assertGreater(contrast(ACCENT, "000000"), READABLE)

    def test_black_words_stay_on_a_deepest_step_the_paper_would_read_better_on(self) -> None:
        """A dark accent stops the black words just above the floor, where white reads a little better: still black."""
        dark = Palette(accent="1F5FA9", ink="000000")
        deepest = dark.shade(Palette.SHADES, "ink")
        self.assertGreater(contrast(deepest, dark.paper), contrast(deepest, dark.ink))
        self.assertEqual(dark.ink, dark.shade_words(deepest, "ink", None))


class TheLookLeftUnsaid(unittest.TestCase):
    def test_accent_is_what_a_project_that_says_nothing_gets(self) -> None:
        for ink in INKS:
            said = theme_of(ink, "accent")
            unsaid = theme_of(ink, None)
            self.assertEqual("accent", unsaid.shade_look)
            for level in LEVELS:
                with self.subTest(ink=ink, level=level):
                    ground = unsaid.palette.shade(level)
                    self.assertEqual(ground, said.palette.shade(level, "accent"))
                    self.assertEqual(unsaid.palette.thinned(level / Palette.SHADES), ground)
                    self.assertEqual(unsaid.palette.words_on(ground, 12.0), said.palette.shade_words(ground, "accent", 12.0, False))

    def test_a_name_that_is_not_a_look_is_refused_not_dropped(self) -> None:
        for look in ("Ink", "dark", "", 2, True):
            with self.subTest(look=look), self.assertRaises(ThemeError) as refused:
                theme_from({"shade_look": look})
            self.assertIn("shade_look", str(refused.exception))
            self.assertIn("'ink'", str(refused.exception))

    def test_the_default_theme_says_accent(self) -> None:
        self.assertEqual("accent", DEFAULT.shade_look)


class OnceBaked(unittest.TestCase):
    """The deck a project gets: the ground and the words of each shaded cell, as PowerPoint reads them."""

    @staticmethod
    def baked(theme):
        from pptx_agent_maker.write import add_page, new_deck, save

        with tempfile.TemporaryDirectory() as tmp:
            deck = new_deck(theme)
            page = build({"type": "board", "title": "だい", "table": TABLE}, theme)
            add_page(deck, page.build(), page.theme)
            path = save(deck, Path(tmp) / "shaded.pptx")
            with zipfile.ZipFile(path) as archive:
                xml = archive.read("ppt/slides/slide1.xml").decode("utf-8")
            found = checks.run_all(path)
        cells = {"".join(re.findall(r"<a:t>(.*?)</a:t>", cell)): cell for cell in re.findall(r"<a:tc[ >].*?</a:tc>", xml, re.S)}
        ground = lambda words: re.search(r'<a:tcPr[^>]*>.*?<a:srgbClr val="([0-9A-F]{6})"', cells[words], re.S).group(1)
        ink = lambda words: re.search(r'<a:rPr[^>]*>.*?<a:srgbClr val="([0-9A-F]{6})"', cells[words], re.S).group(1)
        return {level: (ground(f"{level * 25}%"), ink(f"{level * 25}%")) for level in LEVELS}, found

    def test_ink_look_bakes_the_steps_with_the_body_colour_and_the_checks_find_nothing(self) -> None:
        for ink in INKS:
            theme = theme_of(ink, "ink")
            cells, found = self.baked(theme)
            for level, (ground, words) in cells.items():
                with self.subTest(ink=ink, level=level):
                    self.assertEqual(theme.palette.shade(level, "ink"), ground)
                    self.assertEqual(ink, words)
            with self.subTest(ink=ink, what="checks"):
                self.assertEqual([], found)

    def test_accent_look_bakes_what_it_always_baked(self) -> None:
        for ink in INKS:
            theme = theme_of(ink, None)
            cells, _found = self.baked(theme)
            for level, (ground, words) in cells.items():
                with self.subTest(ink=ink, level=level):
                    self.assertEqual(theme.palette.thinned(level / Palette.SHADES), ground)
                    self.assertEqual(theme.palette.words_on(ground, theme.type.body), words)


if __name__ == "__main__":
    unittest.main()
