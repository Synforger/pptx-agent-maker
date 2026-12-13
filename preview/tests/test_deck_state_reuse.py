"""A deck that is drawn again draws only the pages that changed, and the pictures that come out are the ones of drawing them all.

LibreOffice and poppler are not started: the conversion and the rasterising are swapped for a drawing in which a page's
picture is what its slide holds and a page that is empty has none, so these tests see which pages are asked for and
what the store holds afterwards. Drawing a deck for real is in `test_reuse_pixels.py`.
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path

import pytest
from reuse_decks import edit_parts, make_deck, page_part, replaced_in, with_field_box, without_the_number_in

from pptx_live_preview import state as st
from pptx_live_preview.render import Rasterized, RenderError, read_numbering


class Drawing:
    """Stands in for `to_pdf` and `rasterize`: counts which pages carry something when a deck is converted."""

    def __init__(self) -> None:
        self.converted: list[list[int]] = []  # for each conversion, the positions of the pages that were not empty
        self.rasterised: list[list[int] | None] = []
        self.fails_when_pages_are_empty = False

    def to_pdf(self, pptx: Path, work_dir: Path, profile: Path) -> Path:
        numbering = read_numbering(pptx)
        assert numbering is not None
        with zipfile.ZipFile(pptx) as deck:
            pictures = [self._picture(deck.read(part)) for part in numbering.parts]
        if self.fails_when_pages_are_empty and "" in pictures:
            raise RenderError("soffice failed: this deck is not to be drawn")
        self.converted.append([position for position, picture in enumerate(pictures) if picture])
        work_dir.mkdir(parents=True, exist_ok=True)
        pdf = work_dir / f"{pptx.stem}.pdf"
        pdf.write_text(json.dumps(pictures), encoding="utf-8")
        return pdf

    def rasterize(self, pdf: Path, work_dir: Path, dpi: int = 200, *, pages=None, expected=None) -> Rasterized:
        pictures = json.loads(pdf.read_text(encoding="utf-8"))
        if expected is not None and len(pictures) != expected:
            raise RenderError("the pdf has other pages than the deck")
        wanted = list(range(len(pictures))) if pages is None else sorted(set(pages))
        self.rasterised.append(None if pages is None else wanted)
        (work_dir / "full").mkdir(parents=True, exist_ok=True)
        (work_dir / "small").mkdir(parents=True, exist_ok=True)
        full, small = [], []
        for position in wanted:
            page, thumb = work_dir / "full" / f"page-{position + 1}.jpg", work_dir / "small" / f"thumb-{position + 1}.jpg"
            page.write_bytes(f"full {pictures[position]}".encode())
            thumb.write_bytes(f"small {pictures[position]}".encode())
            full.append(page)
            small.append(thumb)
        return Rasterized(pages=full, thumbs=small)

    @staticmethod
    def _picture(slide: bytes) -> str:
        """What a page shows: what its slide holds, or nothing for a slide with nothing on it."""
        if b"<a:t>" not in slide and b"<p:pic>" not in slide:
            return ""
        return hashlib.sha256(slide).hexdigest()[:16]


@pytest.fixture
def drawing(monkeypatch: pytest.MonkeyPatch) -> Drawing:
    made = Drawing()
    monkeypatch.setattr(st, "to_pdf", made.to_pdf)
    monkeypatch.setattr(st, "rasterize", made.rasterize)
    return made


def _state(tmp_path: Path, texts: list[str]) -> st.DeckState:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", texts))
    return st.DeckState(deck, cache_dir=tmp_path / "cache")


def _drawn_again(state: st.DeckState, *, rebuild: bool = False) -> None:
    state.rerender_if_stale(force=True, rebuild=rebuild)
    assert state.error is None, state.error


def _pictures(state: st.DeckState) -> list[bytes]:
    """The full-size picture of each page, in order."""
    assert state.cache.current is not None
    return [state.cache.page_path(page).read_bytes() for page in state.cache.current.pages]


def _reorder(deck: Path, order: list[int]) -> None:
    with zipfile.ZipFile(deck) as archive:
        presentation = archive.read("ppt/presentation.xml").decode("utf-8")
    entries = re.findall(r"<p:sldId [^>]*/>", presentation)
    moved = "".join(entries[position] for position in order)
    text = re.sub(r"<p:sldIdLst>.*?</p:sldIdLst>", lambda _: f"<p:sldIdLst>{moved}</p:sldIdLst>", presentation, flags=re.S)
    edit_parts(deck, lambda name, data: text.encode("utf-8") if name == "ppt/presentation.xml" else data)


def test_the_first_drawing_draws_every_page_and_keeps_a_key_for_each(tmp_path: Path, drawing: Drawing) -> None:
    state = _state(tmp_path, ["one", "two", "three"])
    _drawn_again(state)
    assert drawing.converted == [[0, 1, 2]] and drawing.rasterised == [None]
    assert state.cache.current is not None and len(state.cache.current.keys) == 3


def test_pages_that_only_changed_places_are_drawn_by_no_conversion_at_all(tmp_path: Path, drawing: Drawing) -> None:
    state = _state(tmp_path, ["one", "two", "three", "four"])
    _drawn_again(state)
    before = _pictures(state)
    _reorder(state.pptx, [2, 0, 3, 1])
    _drawn_again(state)
    assert drawing.converted == [[0, 1, 2, 3]], "the second drawing did not start LibreOffice"
    assert _pictures(state) == [before[2], before[0], before[3], before[1]]
    assert state.cache.current is not None and len(list(state.cache.pages_dir.glob("*.jpg"))) == 4


def test_a_page_whose_words_changed_is_the_only_page_drawn_and_the_deck_is_as_if_drawn_whole(
        tmp_path: Path, drawing: Drawing) -> None:
    state = _state(tmp_path, ["one", "two", "three", "four"])
    _drawn_again(state)
    replaced_in(state.pptx, page_part(2), b">three<", b">THREE<")
    _drawn_again(state)
    assert drawing.converted[-1] == [2], "the deck LibreOffice was given had that page and no other"
    assert drawing.rasterised[-1] == [2]
    partly = _pictures(state)
    _drawn_again(state, rebuild=True)
    assert drawing.converted[-1] == [0, 1, 2, 3]
    assert _pictures(state) == partly


def test_pages_moved_and_one_changed_draw_the_one_that_changed(tmp_path: Path, drawing: Drawing) -> None:
    state = _state(tmp_path, ["one", "two", "three", "four"])
    _drawn_again(state)
    _reorder(state.pptx, [1, 0, 2, 3])
    replaced_in(state.pptx, page_part(3), b">four<", b">FOUR<")
    _drawn_again(state)
    assert drawing.converted[-1] == [3]
    partly = _pictures(state)
    _drawn_again(state, rebuild=True)
    assert _pictures(state) == partly


def test_the_refresh_draws_every_page_whatever_the_store_holds(tmp_path: Path, drawing: Drawing) -> None:
    state = _state(tmp_path, ["one", "two"])
    _drawn_again(state)
    _drawn_again(state, rebuild=True)
    assert drawing.converted == [[0, 1], [0, 1]]


def test_a_page_that_prints_the_date_is_drawn_every_time_the_deck_is(tmp_path: Path, drawing: Drawing) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two", "three"]))
    with_field_box(deck, page_part(1), "datetime1")
    state = st.DeckState(deck, cache_dir=tmp_path / "cache")
    _drawn_again(state)
    replaced_in(deck, page_part(2), b">three<", b">THREE<")
    _drawn_again(state)
    assert drawing.converted[-1] == [1, 2], "the page with the date, and the page that changed"


def test_a_picture_the_store_lost_is_drawn_again(tmp_path: Path, drawing: Drawing) -> None:
    state = _state(tmp_path, ["one", "two", "three"])
    _drawn_again(state)
    assert state.cache.current is not None
    state.cache.thumb_path(state.cache.current.pages[1]).unlink()
    _reorder(state.pptx, [0, 2, 1])
    _drawn_again(state)
    assert drawing.converted[-1] == [2], "the page that lost its picture is the one drawn (= it stands at 2 now)"
    assert len(list(state.cache.thumbs_dir.glob("*.jpg"))) == 3


def test_where_the_deck_of_the_changed_pages_cannot_be_drawn_every_page_is_drawn(tmp_path: Path, drawing: Drawing) -> None:
    state = _state(tmp_path, ["one", "two", "three"])
    _drawn_again(state)
    drawing.fails_when_pages_are_empty = True
    replaced_in(state.pptx, page_part(0), b">one<", b">ONE<")
    _drawn_again(state)
    assert drawing.converted[-1] == [0, 1, 2]
    assert state.error is None


def test_where_every_conversion_fails_the_failure_is_told(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                          drawing: Drawing) -> None:
    state = _state(tmp_path, ["one", "two"])
    _drawn_again(state)

    def fails(pptx: Path, work_dir: Path, profile: Path) -> Path:
        raise RenderError("soffice failed: nothing converts")

    monkeypatch.setattr(st, "to_pdf", fails)
    replaced_in(state.pptx, page_part(0), b">one<", b">ONE<")
    state.rerender_if_stale(force=True)
    assert state.error is not None and "nothing converts" in state.error


def test_a_store_written_before_pages_had_keys_is_drawn_whole_once_and_has_keys_after(
        tmp_path: Path, drawing: Drawing) -> None:
    state = _state(tmp_path, ["one", "two"])
    _drawn_again(state)
    index = state.cache.index_path
    stored = json.loads(index.read_text(encoding="utf-8"))
    stored.pop("keys")
    index.write_text(json.dumps(stored), encoding="utf-8")
    reopened = st.DeckState(state.pptx, cache_dir=tmp_path / "cache")
    assert reopened.cache.current is not None and reopened.cache.current.keys == ()
    replaced_in(reopened.pptx, page_part(0), b">one<", b">ONE<")
    _drawn_again(reopened)
    assert drawing.converted[-1] == [0, 1]
    assert reopened.cache.current is not None and len(reopened.cache.current.keys) == 2
