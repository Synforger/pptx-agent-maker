"""Moving pages through the editor the preview was started with, asked of a real server over HTTP.

pytest runs it. A fake deck is a line of page names, and the fake editor rewrites that line.
"""

from __future__ import annotations

import http.client
import json
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path

import pytest

from pptx_live_preview import __main__ as entry
from pptx_live_preview import state as st
from pptx_live_preview.render import Rasterized
from pptx_live_preview.server import QuietThreadingHTTPServer, make_handler

WAIT_S = 5.0
POLL_S = 0.01
SERVER_POLL_S = 0.02
PAGES = ["cover", "agenda", "result"]
MOVES = "/api/decks/talk/moves"
LAST_FIRST = {"moves": [[2, 0]]}


class FakeEditor:
    """Builds a deck by writing the names of its pages; says no, or waits, when a test tells it to."""

    def __init__(self) -> None:
        self.can_edit = True
        self.reason: str | None = None
        self.fault: Exception | None = None
        self.moves: list[tuple[str, list[tuple[int, int]]]] = []
        self.begun = threading.Event()
        self.let_go = threading.Event()
        self.let_go.set()

    def editable(self, pptx: Path) -> bool:
        return self.can_edit

    def move(self, pptx: Path, moves: Sequence[tuple[int, int]]) -> None:
        self.moves.append((pptx.name, list(moves)))
        self.begun.set()
        assert self.let_go.wait(WAIT_S)
        if self.reason is not None:
            raise ValueError(self.reason)
        if self.fault is not None:
            raise self.fault
        pages = pptx.read_text().split()
        for source, target in moves:
            if max(source, target) >= len(pages):
                raise ValueError("there is no such page")
            pages.insert(target, pages.pop(source))
        pptx.write_text(" ".join(pages))


@pytest.fixture
def decks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> st.DeckSet:
    def fake_to_pdf(pptx: Path, work_dir: Path, profile: Path) -> Path:
        pdf = work_dir / "deck.pdf"
        pdf.write_bytes(pptx.read_bytes())
        return pdf

    def fake_rasterize(pdf: Path, work_dir: Path, dpi: int) -> Rasterized:
        pages, thumbs = [], []
        for i, name in enumerate(pdf.read_text().split()):
            for kind, out in (("page", pages), ("thumb", thumbs)):
                picture = work_dir / f"{kind}-{i}.jpg"
                picture.write_text(f"{kind} {name}")
                out.append(picture)
        return Rasterized(pages=pages, thumbs=thumbs)

    monkeypatch.setattr(st, "to_pdf", fake_to_pdf)
    monkeypatch.setattr(st, "rasterize", fake_rasterize)
    folder = tmp_path / "decks"
    folder.mkdir()
    (folder / "talk.pptx").write_text(" ".join(PAGES))
    found = st.DeckSet(folder)
    found.rescan_and_rerender(force=True)
    return found


Ask = Callable[..., tuple[int, object]]


def serving(server: QuietThreadingHTTPServer) -> Iterator[Ask]:
    threading.Thread(target=server.serve_forever, args=(SERVER_POLL_S,), daemon=True).start()
    port = server.server_address[1]

    def ask(path: str, body: object = None, *, method: str = "GET",
            headers: dict[str, str] | None = None) -> tuple[int, object]:
        """The status, and the body as JSON where it is JSON. A `body` makes it a POST."""
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=WAIT_S)
        sent = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        connection.request("POST" if sent is not None else method, path, body=sent, headers=headers or {})
        answer = connection.getresponse()
        text = answer.read()
        connection.close()
        is_json = answer.getheader("Content-Type") == "application/json"
        return answer.status, json.loads(text) if is_json else text

    yield ask
    server.shutdown()
    server.server_close()


@pytest.fixture
def editor() -> FakeEditor:
    return FakeEditor()


@pytest.fixture
def ask(decks: st.DeckSet, editor: FakeEditor) -> Iterator[Ask]:
    yield from serving(QuietThreadingHTTPServer(("127.0.0.1", 0), make_handler(decks, editor)))


@pytest.fixture
def ask_without_editor(decks: st.DeckSet) -> Iterator[Ask]:
    yield from serving(QuietThreadingHTTPServer(("127.0.0.1", 0), make_handler(decks)))


def shown(ask: Ask) -> list[str]:
    """The names of the pages the preview shows, read from its pictures."""
    hashes = ask("/api/decks/talk")[1]["pages"]
    return [ask(f"/api/pages/talk/{h}.jpg")[1].decode().removeprefix("page ") for h in hashes]


def settled(ask: Ask) -> dict:
    """The deck's detail once no move of it is running."""
    deadline = time.monotonic() + WAIT_S
    while time.monotonic() < deadline:
        detail = ask("/api/decks/talk")[1]
        if not detail["moving"]:
            return detail
        time.sleep(POLL_S)
    raise AssertionError("the move never ended")


def test_a_move_is_written_and_then_drawn(ask: Ask, editor: FakeEditor, decks: st.DeckSet) -> None:
    before = decks.version
    assert ask(MOVES, LAST_FIRST) == (200, {"ok": True})
    assert editor.moves == [("talk.pptx", [(2, 0)])]
    settled(ask)
    assert shown(ask) == ["result", "cover", "agenda"]
    assert decks.version > before  # open pages are woken


def test_several_moves_reach_the_editor_together_and_in_turn(ask: Ask, editor: FakeEditor) -> None:
    assert ask(MOVES, {"moves": [[2, 0], [2, 1]]})[0] == 200
    assert editor.moves == [("talk.pptx", [(2, 0), (2, 1)])]
    settled(ask)
    assert shown(ask) == ["result", "agenda", "cover"]


def test_hundreds_of_moves_are_read(ask: Ask, editor: FakeEditor) -> None:
    assert ask(MOVES, {"moves": [[100, 101]] * 500 + [[2, 0]]})[0] == 422  # read, and refused by the editor
    assert len(editor.moves[0][1]) == 501


def test_a_move_the_editor_cannot_make_says_why_and_changes_nothing(ask: Ask, editor: FakeEditor) -> None:
    editor.reason = "page 1 is the cover and stays first"
    assert ask(MOVES, LAST_FIRST) == (422, {"error": "page 1 is the cover and stays first"})
    assert settled(ask)["moving"] is False
    assert shown(ask) == PAGES


def test_the_reason_shows_no_path(ask: Ask, editor: FakeEditor) -> None:
    editor.reason = "cannot read /home/someone/client/talk.toml"
    assert "someone" not in ask(MOVES, LAST_FIRST)[1]["error"]


def test_a_fault_of_the_editor_is_answered_and_the_next_move_is_taken(ask: Ask, editor: FakeEditor) -> None:
    editor.fault = RuntimeError("broke")
    status, body = ask(MOVES, LAST_FIRST)
    assert status == 500
    assert body["error"]
    editor.fault = None
    assert ask(MOVES, LAST_FIRST)[0] == 200
    settled(ask)


def test_a_second_request_waits_for_the_first(ask: Ask, editor: FakeEditor) -> None:
    editor.let_go.clear()
    first: list[int] = []
    running = threading.Thread(target=lambda: first.append(ask(MOVES, LAST_FIRST)[0]))
    running.start()
    assert editor.begun.wait(WAIT_S)
    assert ask("/api/decks/talk")[1]["moving"] is True
    assert ask(MOVES, {"moves": [[1, 0]]})[0] == 409
    editor.let_go.set()
    running.join(WAIT_S)
    assert first == [200]
    settled(ask)
    assert len(editor.moves) == 1


@pytest.mark.parametrize("body", [
    b"", b"not json", b"[[0, 1]]", b"{}", b'{"moves": []}', b'{"moves": 0}', b'{"moves": [0, 1]}',
    b'{"moves": [[0]]}', b'{"moves": [[0, 1, 2]]}', b'{"moves": [[0, 1], [-1, 0]]}', b'{"moves": [["0", 1]]}',
    b'{"moves": [[true, 0]]}', b'{"moves": [[0.5, 1]]}', b'{"source": 0, "target": 1}',
    b'{"moves": [[0, 1]], "pad": "' + b"x" * 20000 + b'"}',
])
def test_a_request_names_its_moves(ask: Ask, editor: FakeEditor, body: bytes) -> None:
    assert ask(MOVES, body)[0] == 400
    assert editor.moves == []


def test_the_page_is_told_which_deck_can_be_edited(ask: Ask, editor: FakeEditor) -> None:
    assert ask("/api/meta?deck=talk")[1]["editable"] is True
    assert ask("/api/meta?deck=nope")[1]["editable"] is False
    assert ask("/api/meta")[1]["editable"] is False
    editor.can_edit = False
    assert ask("/api/meta?deck=talk")[1]["editable"] is False


def test_a_deck_the_editor_cannot_edit_is_not_moved(ask: Ask, editor: FakeEditor) -> None:
    editor.can_edit = False
    assert ask(MOVES, LAST_FIRST)[0] == 404
    assert ask("/api/decks/nope/moves", LAST_FIRST)[0] == 404
    assert editor.moves == []


def test_without_an_editor_there_is_nothing_to_move_with(ask_without_editor: Ask) -> None:
    ask = ask_without_editor
    assert ask("/api/meta?deck=talk")[1]["editable"] is False
    assert ask(MOVES, LAST_FIRST)[0] == 404
    assert ask(MOVES)[0] == 404
    assert shown(ask) == PAGES


def test_a_read_moves_nothing(ask: Ask, editor: FakeEditor) -> None:
    assert ask(MOVES)[0] == 405
    assert editor.moves == []


@pytest.mark.parametrize("headers", [
    {"Origin": "https://elsewhere.example"},
    {"Sec-Fetch-Site": "cross-site"},
    {"Sec-Fetch-Site": "same-site"},
    {"Host": "elsewhere.example"},
])
def test_another_page_cannot_move(ask: Ask, editor: FakeEditor, headers: dict[str, str]) -> None:
    assert ask(MOVES, LAST_FIRST, headers=headers)[0] == 403
    assert editor.moves == []


def test_the_editor_given_to_start_reaches_the_server(
    decks: st.DeckSet, editor: FakeEditor, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(entry, "_first_drawing", lambda deckset: None)
    for ask in serving(entry.start(decks, 0, editor)):
        assert ask("/api/meta?deck=talk")[1]["editable"] is True


def test_the_page_has_an_edit_button_and_no_grid(ask: Ask) -> None:
    page = ask("/")[1].decode()
    assert 'id="editBtn"' in page
    assert 'id="cancelEditBtn"' in page
    assert "function grabPage" in page  # the script that drags is folded in
    for gone in ('id="grid"', 'id="gridBtn"', "gridCells", "grid overview", "expand all", "stripMode"):
        assert gone not in page
