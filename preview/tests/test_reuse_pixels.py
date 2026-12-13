"""A deck drawn by its changed pages alone comes out as the deck drawn whole, pixel for pixel.

LibreOffice and poppler are started for real, so this runs only where they are. A typeface the machine does not have
is drawn in one the machine picks, and the pick changes from one drawing to the next, so the deck here uses the one
every machine has. Each step draws the deck by what changed and draws it again whole, and holds the first to the second.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from reuse_decks import MASTER, make_deck, page_part, picture, replaced_in, with_field_box, without_the_number_in

from pptx_live_preview import state as st
from pptx_live_preview.render import RenderError, pdftoppm_bin, soffice_bin

#: What a test is given: a profile that has never run starts slowly, and each step draws the deck twice.
LIMIT_SECONDS = 400
PAGES = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel"]


def _has_libreoffice() -> bool:
    try:
        soffice_bin(), pdftoppm_bin()
    except RenderError:
        return False
    return shutil.which("pdfinfo") is not None


needs_libreoffice = pytest.mark.skipif(not _has_libreoffice(), reason="LibreOffice and poppler are needed")


class Conversions:
    """Wraps the conversion: which deck each conversion was given."""

    def __init__(self, real) -> None:
        self.real = real
        self.folders: list[str] = []

    def to_pdf(self, pptx: Path, work_dir: Path, profile: Path) -> Path:
        self.folders.append(work_dir.name)
        return self.real(pptx, work_dir, profile)


def _pictures(state: st.DeckState) -> list[tuple[bytes, bytes]]:
    """The full-size and the small picture of each page, in order."""
    assert state.cache.current is not None
    return [(state.cache.page_path(page).read_bytes(), state.cache.thumb_path(page).read_bytes())
            for page in state.cache.current.pages]


def _deck(folder: Path) -> Path:
    deck = without_the_number_in(make_deck(folder / "deck.pptx", PAGES, pictures={1: picture("red"), 4: picture("blue")}))
    with_field_box(deck, MASTER, "slidenum")  # every page prints the place it stands at
    with_field_box(deck, page_part(3), "datetime1")  # and one the date of the day
    replaced_in(deck, page_part(6), b"<p:sld ", b'<p:sld show="0" ')  # and one is hidden
    return deck


@needs_libreoffice
@pytest.mark.timeout(LIMIT_SECONDS)
def test_a_deck_drawn_by_what_changed_is_the_deck_drawn_whole(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    conversions = Conversions(st.to_pdf)
    monkeypatch.setattr(st, "to_pdf", conversions.to_pdf)
    deck = _deck(tmp_path)
    state = st.DeckState(deck, cache_dir=tmp_path / "cache")
    state.rerender_if_stale(force=True)
    assert state.error is None, state.error
    first = _pictures(state)
    assert len(first) == len(PAGES)
    if _pictures_differ_between_drawings(state):
        pytest.skip("this machine's soffice does not draw one deck twice the same, so there is nothing to hold to")

    steps = [
        ("two pages swap places", lambda: _swap_first_two_pages(deck)),
        ("the words of a page change", lambda: replaced_in(deck, page_part(2), b">charlie<", b">CHARLIE<")),
        ("the master changes", lambda: replaced_in(deck, MASTER, b"<a:t>1</a:t>", b"<a:t>2</a:t>")),
    ]
    for name, change in steps:
        change()
        before = len(conversions.folders)
        state.rerender_if_stale(force=True)
        assert state.error is None, f"{name}: {state.error}"
        by_what_changed = _pictures(state)
        kept = [key for key in (state.cache.current.keys if state.cache.current else ()) if key is not None]
        state.rerender_if_stale(force=True, rebuild=True)
        assert state.error is None, f"{name}: {state.error}"
        assert by_what_changed == _pictures(state), f"{name}: the pages drawn by what changed are not the pages drawn whole"
        assert by_what_changed != first or name == "the master changes", f"{name}: nothing changed in the pictures"
        if name != "the master changes":
            assert conversions.folders[before:before + 1] == ["partial"], f"{name}: the deck of what changed was not drawn"
        first = by_what_changed
        assert kept


def _swap_first_two_pages(deck: Path) -> None:
    import re
    import zipfile

    from reuse_decks import edit_parts

    with zipfile.ZipFile(deck) as archive:
        presentation = archive.read("ppt/presentation.xml").decode("utf-8")
    entries = re.findall(r"<p:sldId [^>]*/>", presentation)
    moved = "".join([entries[1], entries[0], *entries[2:]])
    text = re.sub(r"<p:sldIdLst>.*?</p:sldIdLst>", lambda _: f"<p:sldIdLst>{moved}</p:sldIdLst>", presentation, flags=re.S)
    edit_parts(deck, lambda name, data: text.encode("utf-8") if name == "ppt/presentation.xml" else data)


def _pictures_differ_between_drawings(state: st.DeckState) -> bool:
    """Whether drawing the deck whole again gives other pictures (= the machine's soffice is not steady)."""
    before = _pictures(state)
    state.rerender_if_stale(force=True, rebuild=True)
    return _pictures(state) != before
