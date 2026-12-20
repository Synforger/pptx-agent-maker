"""A chapter of the page list that the operator closed stays closed until the operator goes to a page in it.

Run in a headless Chrome (skipped where there is none, or no node): the preview shows a deck of three chapters, the
chapter of the page being looked at is closed by hand, and then the page changes by scrolling the screen or the deck is
written again. A page reached by key, a typed number or a press on the list opens its chapter, as before.
Set PREVIEW_ASSETS to a folder of another version of the page's files to run the same scenes against it.
"""

from __future__ import annotations

import http.server
import json
import os
import threading
from pathlib import Path

import pytest
from test_outline import build_deck, title
from test_window_no_jump import CHROME, NODE, Scene, _fake_render

from pptx_live_preview import server as server_module
from pptx_live_preview import state as st
from pptx_live_preview.server import QuietThreadingHTTPServer, make_handler

DECK = "talk"
CHAPTERS = ("One", "Two", "Three")
PAGES_PER_CHAPTER = 3
FIRST_SLIDE_ID = 256  # build_deck's own first id
FRAME = "/"
SCENE_TIMEOUT_S = 40

pytestmark = [pytest.mark.release_only,
              pytest.mark.skipif(NODE is None or CHROME is None, reason="node and Chrome are needed"),
              pytest.mark.timeout(SCENE_TIMEOUT_S)]

# Whether the chapter named `name` is open in the page list, and the page the window is at
OPEN_OF = "[...document.querySelectorAll('#filmstrip .node')].find((n) => n.querySelector('.nodeName').textContent === '{name}')"
IS_OPEN = OPEN_OF + ".classList.contains('open')"
IS_CLOSED = "!" + IS_OPEN
CLOSE = OPEN_OF + ".querySelector('.fold').click()"
LOOKING = "JSON.stringify({page: S.page, " + ", ".join(f"{name.lower()}: {IS_OPEN.format(name=name)}" for name in CHAPTERS) + "})"
SCROLL_TO = ("[...$('pages').children].find((f) => f.dataset.page === '{page}').scrollIntoView({{block: 'start'}})")
PRESS = "document.dispatchEvent(new KeyboardEvent('keydown', {{key: '{key}', bubbles: true}}))"


def _write_deck(path: Path, *, words: str) -> None:
    """The deck with its pages in three chapters; `words` is the title of the first page."""
    count = len(CHAPTERS) * PAGES_PER_CHAPTER
    ids = list(range(FIRST_SLIDE_ID, FIRST_SLIDE_ID + count))
    sections = [(name, ids[at * PAGES_PER_CHAPTER:(at + 1) * PAGES_PER_CHAPTER]) for at, name in enumerate(CHAPTERS)]
    build_deck(path, [title(words)] + [title(f"page {number}") for number in range(2, count + 1)], sections=sections)


class ChapterScene:
    """The preview with one deck of three chapters, and the page that holds its frame; `rewrite` writes the deck again."""

    run = Scene.run  # what a scene does with a scenario does not depend on what the preview shows
    control = Scene.control

    def __init__(self, folder: Path, monkeypatch) -> None:
        assets = os.environ.get("PREVIEW_ASSETS")
        if assets:
            monkeypatch.setattr(server_module, "ASSETS", Path(assets))
        self.pptx = folder / f"{DECK}.pptx"
        _write_deck(self.pptx, words="page 1")
        self.decks = st.DeckSet(folder)
        self.decks.rescan_and_rerender(force=True)
        self.preview = QuietThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.decks))
        threading.Thread(target=self.preview.serve_forever, args=(0.02,), daemon=True).start()
        threading.Thread(target=st.watch, args=(self.decks, 0.1), daemon=True).start()
        self.controls = {"rewrite": self._rewrite}
        self.page = self._serve_page(f"http://localhost:{self.preview.server_address[1]}")

    def _rewrite(self) -> None:
        _write_deck(self.pptx, words="page 1, written again")
        self.decks.rescan_and_rerender(force=True)

    def _serve_page(self, preview_url: str) -> str:
        scene = self
        html = f'<iframe src="{preview_url}{FRAME}" style="width:95vw;height:95vh"></iframe>'.encode()

        class Page(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):  # noqa: N802
                name = self.path.removeprefix("/control/")
                if self.path.startswith("/control/") and name in scene.controls:
                    scene.controls[name]()
                    body = b"done"
                else:
                    body = html
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.holder = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=self.holder.serve_forever, args=(0.02,), daemon=True).start()
        return f"http://localhost:{self.holder.server_address[1]}"

    def close(self) -> None:
        self.preview.shutdown()
        self.holder.shutdown()
        self.decks.close()


@pytest.fixture
def scene(tmp_path, monkeypatch):
    monkeypatch.setattr("test_window_no_jump.PAGES_PER_DECK", len(CHAPTERS) * PAGES_PER_CHAPTER)
    _fake_render(monkeypatch)
    folder = tmp_path / "decks"
    folder.mkdir()
    made = ChapterScene(folder, monkeypatch)
    yield made
    made.close()


def _step(js: str) -> dict:
    return {"do": "eval", "frame": FRAME, "js": js}


def _until(js: str) -> dict:
    return {"do": "until", "frame": FRAME, "js": js}


def _look(name: str) -> dict:
    return {"do": "state", "frame": FRAME, "js": LOOKING, "as": name}


def _with_chapter_one_closed() -> list[dict]:
    """The steps up to the first chapter, which holds the first page and was open when the deck came, closed by hand."""
    return [
        _until("typeof S !== 'undefined' && !!S.details.talk && document.querySelectorAll('#filmstrip .node').length === 3"),
        _until(IS_OPEN.format(name="One")),
        _step(CLOSE.format(name="One")),
        _until(IS_CLOSED.format(name="One")),
    ]


def test_a_deck_the_window_opens_for_the_first_time_has_the_chapter_of_its_page_open(scene, tmp_path):
    """Nothing is remembered of the deck yet: the chapter the window is in is open, and no other."""
    seen = scene.run(tmp_path, [
        _until("typeof S !== 'undefined' && !!S.details.talk && document.querySelectorAll('#filmstrip .node').length === 3"),
        _look("first"),
    ])
    assert seen["first"] == {"page": 1, "one": True, "two": False, "three": False}


def test_a_chapter_closed_by_hand_stays_closed_while_the_screen_is_scrolled_through_it(scene, tmp_path):
    """Scrolling the screen to the next pages of the chapter changes the page, and must not open the chapter again."""
    seen = scene.run(tmp_path, [
        *_with_chapter_one_closed(),
        _step(SCROLL_TO.format(page=2)),
        _until("S.page === 2"),
        _step(SCROLL_TO.format(page=3)),
        _until("S.page === 3"),
        {"do": "wait", "ms": 500},
        _look("after"),
    ])
    assert seen["after"] == {"page": 3, "one": False, "two": False, "three": False}


def test_a_chapter_closed_by_hand_stays_closed_when_the_deck_is_written_again(scene, tmp_path):
    """The list is built again for the new version of the deck, and its chapters are as the operator left them."""
    seen = scene.run(tmp_path, [
        *_with_chapter_one_closed(),
        {"do": "get", "url": f"{scene.page}/control/rewrite"},
        _until("S.details.talk.titles[0] === 'page 1, written again'"),
        _until("document.querySelectorAll('#filmstrip .node').length === 3"),
        {"do": "wait", "ms": 500},
        _look("after"),
    ])
    assert seen["after"] == {"page": 1, "one": False, "two": False, "three": False}


def test_a_page_reached_by_key_opens_its_closed_chapter(scene, tmp_path):
    """The operator steps from the last page of a closed chapter to the next chapter's: that chapter is shown, as before."""
    last = PAGES_PER_CHAPTER
    seen = scene.run(tmp_path, [
        _until("typeof S !== 'undefined' && !!S.details.talk && document.querySelectorAll('#filmstrip .node').length === 3"),
        _step(f"setPage({last}, {{scroll: true}})"),
        _until(f"S.page === {last} && !S.scrolling"),
        _step(CLOSE.format(name="One")),
        _until(IS_CLOSED.format(name="One")),
        _step(PRESS.format(key="ArrowRight")),
        _until(f"S.page === {last + 1}"),
        {"do": "wait", "ms": 300},
        _look("after"),
    ])
    assert seen["after"] == {"page": last + 1, "one": False, "two": True, "three": False}


def test_a_deck_whose_chapters_come_after_its_pages_opens_the_chapter_of_its_page_when_they_come(scene, tmp_path):
    """While a deck is drawn its pages come before its chapters (= the outline is read once every page is drawn), so
    the first list a window builds may be flat: the chapter of its page opens when the chapters come."""
    deck = scene.decks.deck(DECK)
    deck.outline = st.outline_mod.Outline()  # as it is while the deck is still being drawn
    seen = scene.run(tmp_path, [
        _until("typeof S !== 'undefined' && !!S.details.talk && document.querySelectorAll('#filmstrip .pageRow').length > 0"),
        _until("document.querySelectorAll('#filmstrip .node').length === 0"),
        {"do": "get", "url": f"{scene.page}/control/rewrite"},
        _until("document.querySelectorAll('#filmstrip .node').length === 3"),
        {"do": "wait", "ms": 300},
        _look("after"),
    ])
    assert seen["after"] == {"page": 1, "one": True, "two": False, "three": False}
