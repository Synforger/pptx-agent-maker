"""A deck in which only the pages asked for are kept and every other page is empty, so that LibreOffice draws just those."""

from __future__ import annotations

import zipfile
from pathlib import Path

from pptx import Presentation
from reuse_decks import make_deck, page_part, picture

from pptx_live_preview.pages import stub_deck
from pptx_live_preview.render import read_numbering


def _parts(deck: Path) -> tuple[str | None, ...]:
    numbering = read_numbering(deck)
    assert numbering is not None
    return numbering.parts


def test_the_pages_asked_for_are_as_they_were_and_the_others_have_nothing_on_them(tmp_path: Path) -> None:
    deck = make_deck(tmp_path / "deck.pptx", ["one", "two", "three", "four"], pictures={1: picture("red")})
    stub = stub_deck(deck, _parts(deck), {1, 3}, tmp_path / "partial" / "deck.pptx")
    assert stub is not None
    with zipfile.ZipFile(deck) as whole, zipfile.ZipFile(stub) as partial:
        for position in (1, 3):
            assert partial.read(page_part(position)) == whole.read(page_part(position))
        for position in (0, 2):
            emptied = partial.read(page_part(position))
            assert b"<a:t>" not in emptied and b"<p:sp>" not in emptied and b"<p:pic>" not in emptied
        assert partial.read("ppt/presentation.xml") == whole.read("ppt/presentation.xml"), "the pages stay where they are"
        assert partial.read("ppt/media/image1.png") == whole.read("ppt/media/image1.png")


def test_an_empty_page_is_on_the_layout_the_page_was_on_and_points_to_nothing_else(tmp_path: Path) -> None:
    deck = make_deck(tmp_path / "deck.pptx", ["one", "two"], pictures={0: picture("red")})
    stub = stub_deck(deck, _parts(deck), {1}, tmp_path / "deck-partial.pptx")
    assert stub is not None
    with zipfile.ZipFile(deck) as whole, zipfile.ZipFile(stub) as partial:
        emptied = partial.read("ppt/slides/_rels/slide1.xml.rels").decode("utf-8")
        assert "slideLayout7.xml" in emptied and "image" not in emptied
        assert partial.read("ppt/slides/_rels/slide2.xml.rels") == whole.read("ppt/slides/_rels/slide2.xml.rels")


def test_the_deck_of_the_pages_asked_for_opens_and_has_as_many_pages_as_the_deck(tmp_path: Path) -> None:
    deck = make_deck(tmp_path / "deck.pptx", ["one", "two", "three"])
    stub = stub_deck(deck, _parts(deck), {0}, tmp_path / "partial.pptx")
    assert stub is not None
    slides = Presentation(stub).slides
    assert len(slides) == 3
    assert [shape.text_frame.text for shape in slides[0].shapes if shape.has_text_frame] == ["one"]
    assert not list(slides[2].shapes)


def test_a_deck_whose_pages_cannot_all_be_found_is_not_made_into_one_of_empty_pages(tmp_path: Path) -> None:
    deck = make_deck(tmp_path / "deck.pptx", ["one", "two"])
    parts = (_parts(deck)[0], None)
    assert stub_deck(deck, parts, {0}, tmp_path / "partial.pptx") is None


def test_a_file_that_is_not_a_deck_is_not_made_into_one_of_empty_pages(tmp_path: Path) -> None:
    broken = tmp_path / "broken.pptx"
    broken.write_bytes(b"not a zip")
    assert stub_deck(broken, ("ppt/slides/slide1.xml",), set(), tmp_path / "partial.pptx") is None
