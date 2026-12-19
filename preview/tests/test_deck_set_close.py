"""A deck set that is closed is watched no more, and a deck that goes while it is drawn is skipped with one line.

External commands (LibreOffice, pdftoppm) are not called: the conversion is replaced, and what is looked at is what
the preview writes to its error log (= `preview.err` of the resident one) and whether its watch ends.
"""

from __future__ import annotations

import os
import threading

import pytest
from test_deck_state import FakeRenderer

from pptx_live_preview import __main__ as entry
from pptx_live_preview import state as st

WATCH_INTERVAL_S = 0.02
#: How long a closed deck set's watch is given to end: far over one round, far under a test's timeout
ENDS_WITHIN_S = 5.0


@pytest.fixture
def fake(monkeypatch):
    renderer = FakeRenderer()
    monkeypatch.setattr(st, "to_pdf", renderer.to_pdf)
    monkeypatch.setattr(st, "rasterize", renderer.rasterize)
    return renderer


def _watching(deckset) -> threading.Thread:
    watching = threading.Thread(target=st.watch, args=(deckset, WATCH_INTERVAL_S), daemon=True)
    watching.start()
    return watching


def test_the_watch_of_a_deck_set_that_is_closed_ends(tmp_path, fake):
    (tmp_path / "w1.pptx").write_bytes(b"x")
    deckset = st.DeckSet(tmp_path)
    watching = _watching(deckset)
    deckset.close()
    watching.join(ENDS_WITHIN_S)
    assert not watching.is_alive()


def test_a_closed_deck_set_tells_nothing_when_it_is_walked_again(tmp_path, fake, capsys):
    """The pool is shut down with the set; a round that comes after must not raise or print."""
    (tmp_path / "w1.pptx").write_bytes(b"x")
    deckset = st.DeckSet(tmp_path)
    deckset.close()
    deckset.rescan_and_rerender(force=True)
    deckset.rescan_and_rerender()
    assert capsys.readouterr().err == ""


def test_the_watch_of_a_deck_set_closed_under_a_round_ends_without_a_word(tmp_path, fake, capsys):
    """A round that is running when the set closes fails because the pool is gone: that is the end, not an error."""
    (tmp_path / "w1.pptx").write_bytes(b"x")
    deckset = st.DeckSet(tmp_path)

    def pool_gone(*args, **kwargs):
        deckset.close()
        raise RuntimeError("cannot schedule new futures after shutdown")

    deckset._pool.map = pool_gone  # type: ignore[method-assign]
    watching = _watching(deckset)
    watching.join(ENDS_WITHIN_S)
    assert not watching.is_alive()
    assert capsys.readouterr().err == ""


def test_closing_a_switchboard_closes_every_project_and_ends_its_watch(tmp_path, fake):
    for name in ("alpha", "beta"):
        (tmp_path / name).mkdir()
    board = st.Switchboard({name: st.DeckSet(tmp_path / name) for name in ("alpha", "beta")})
    watching = _watching(board)
    board.close()
    watching.join(ENDS_WITHIN_S)
    assert not watching.is_alive()
    assert all(board.get(name).closed.is_set() for name in ("alpha", "beta"))


def test_the_end_of_the_server_closes_the_deck_set(tmp_path, monkeypatch):
    class Server:
        server_address = ("127.0.0.1", 0)

        def serve_forever(self):
            raise KeyboardInterrupt

        def shutdown(self):
            pass

    deckset = st.DeckSet(tmp_path)
    monkeypatch.setattr(entry, "start", lambda *args, **kwargs: Server())
    assert entry.serve(deckset, 0, no_open=True) == 0
    assert deckset.closed.is_set()


# ---- a deck that goes while it is drawn -----------------------------------

def _builder_removes_the_deck(fake, monkeypatch):
    """The conversion, after which the deck is gone (= a builder that replaces it, or the folder cleaned)."""
    converted = fake.to_pdf

    def to_pdf(pptx, work_dir, profile):
        pdf = converted(pptx, work_dir, profile)
        pptx.unlink()
        return pdf

    monkeypatch.setattr(st, "to_pdf", to_pdf)
    return converted


def test_a_deck_that_goes_while_it_is_drawn_is_skipped_with_one_line(tmp_path, fake, monkeypatch, capsys):
    (tmp_path / "w1.pptx").write_bytes(b"x")
    _builder_removes_the_deck(fake, monkeypatch)
    deckset = st.DeckSet(tmp_path)
    deckset.rescan_and_rerender(force=True)
    assert capsys.readouterr().err.splitlines() == ["deck gone while rendering: w1"]


def test_a_deck_that_goes_while_it_is_drawn_is_no_failure_of_the_deck(tmp_path, fake, monkeypatch):
    pptx = tmp_path / "w1.pptx"
    pptx.write_bytes(b"x")
    _builder_removes_the_deck(fake, monkeypatch)
    deck = st.DeckState(pptx, cache_dir=tmp_path / "cache")
    assert deck.rerender_if_stale(force=True) is False
    assert deck.error is None


def test_a_deck_that_is_back_is_drawn_as_usual_by_the_next_rounds(tmp_path, fake, monkeypatch):
    pptx = tmp_path / "w1.pptx"
    pptx.write_bytes(b"x")
    converted = _builder_removes_the_deck(fake, monkeypatch)
    mtime = pptx.stat().st_mtime
    deck = st.DeckState(pptx, cache_dir=tmp_path / "cache")
    deck.rerender_if_stale(force=True)
    monkeypatch.setattr(st, "to_pdf", converted)
    pptx.write_bytes(b"x")
    os.utime(pptx, (mtime, mtime))  # back at the time it went: nothing about it says it is new
    assert deck.rerender_if_stale() is False  # first sight of a deck that may be being written
    assert deck.rerender_if_stale() is True
    assert deck.slides == 2


def test_a_failure_that_is_not_the_deck_going_is_still_told(tmp_path, fake, monkeypatch, capsys):
    """A deck that is there and cannot be drawn for another reason keeps its traceback and its error on the page."""
    (tmp_path / "w1.pptx").write_bytes(b"x")

    def to_pdf(pptx, work_dir, profile):
        raise FileNotFoundError("soffice")

    monkeypatch.setattr(st, "to_pdf", to_pdf)
    deckset = st.DeckSet(tmp_path)
    deckset.rescan_and_rerender(force=True)
    assert "Traceback" in capsys.readouterr().err
    assert "FileNotFoundError" in deckset.deck("w1").error
