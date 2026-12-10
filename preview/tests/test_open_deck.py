"""Opening a deck in PowerPoint from the page, asked of a real server over HTTP.

pytest runs it. Nothing is ever opened: the server's `open_deck` is replaced, and the command it runs is
replaced where `opener` itself is asked.
"""

from __future__ import annotations

import http.client
import json
import subprocess
import threading
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pptx_live_preview import opener
from pptx_live_preview import state as st
from pptx_live_preview.server import QuietThreadingHTTPServer, make_handler

WAIT_S = 5.0
# `shutdown` waits for one poll of the serving loop, once for every test.
SERVER_POLL_S = 0.02
OPEN = "/api/decks/talk/open"

Ask = Callable[..., tuple[int, bytes]]


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """The decks the server opened, on a machine that can open them."""
    asked: list[Path] = []
    monkeypatch.setattr(opener, "can_open", lambda: True)
    monkeypatch.setattr(opener, "open_deck", asked.append)
    return asked


@pytest.fixture
def decks(tmp_path: Path) -> st.DeckSet:
    folder = tmp_path / "decks"
    folder.mkdir()
    found = st.DeckSet(folder)
    for file_name in ("talk.pptx", "gone.pptx", "photos.album"):
        pptx = folder / file_name
        pptx.write_bytes(b"x")
        found.decks[pptx.stem] = st.DeckState(pptx)
    (folder / "gone.pptx").unlink()
    return found


@pytest.fixture
def ask(decks: st.DeckSet) -> Iterator[Ask]:
    server = QuietThreadingHTTPServer(("127.0.0.1", 0), make_handler(decks))
    threading.Thread(target=server.serve_forever, args=(SERVER_POLL_S,), daemon=True).start()
    port = server.server_address[1]

    def send(path: str, *headers: tuple[str, str], method: str = "POST") -> tuple[int, bytes]:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=WAIT_S)
        connection.request(method, path, headers=dict(headers))
        answer = connection.getresponse()
        found = answer.status, answer.read()
        connection.close()
        return found

    yield send
    server.shutdown()
    server.server_close()


def test_the_deck_named_is_opened(ask: Ask, opened: list[Path], decks: st.DeckSet) -> None:
    assert ask(OPEN) == (204, b"")
    assert opened == [decks.decks["talk"].pptx]


@pytest.mark.parametrize("header", [
    ("Origin", "http://elsewhere.example"), ("Sec-Fetch-Site", "cross-site"), ("Host", "elsewhere.example"),
])
def test_another_page_cannot_open_a_deck(ask: Ask, opened: list[Path], header: tuple[str, str]) -> None:
    assert ask(OPEN, header)[0] == 403
    assert opened == []


def test_a_get_opens_nothing(ask: Ask, opened: list[Path]) -> None:
    assert ask(OPEN, method="GET")[0] == 405
    assert opened == []


@pytest.mark.parametrize("name", ["nope", "..%2Fdecks%2Ftalk", "talk.pptx"])
def test_only_a_listed_deck_is_opened(ask: Ask, opened: list[Path], name: str) -> None:
    assert ask(f"/api/decks/{name}/open")[0] == 404
    assert opened == []


@pytest.mark.parametrize("name", ["gone", "photos"])
def test_a_deck_without_a_pptx_is_not_opened(ask: Ask, opened: list[Path], name: str) -> None:
    status, body = ask(f"/api/decks/{name}/open")
    assert status == 409
    assert json.loads(body)["error"]
    assert opened == []


def test_a_failure_says_why_without_the_path(ask: Ask, opened: list[Path], monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(pptx: Path) -> None:
        raise OSError(f"PowerPoint could not open the deck: no such file {pptx}")

    monkeypatch.setattr(opener, "open_deck", fail)
    status, body = ask(OPEN)
    assert status == 500
    assert json.loads(body)["error"] == "PowerPoint could not open the deck: no such file <path>"


def test_there_is_no_way_to_open_where_it_cannot_be_done(
        ask: Ask, opened: list[Path], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(opener, "can_open", lambda: False)
    assert ask(OPEN)[0] == 404
    assert ask(OPEN, method="GET")[0] == 404
    assert opened == []


@pytest.mark.parametrize("is_able", [True, False])
def test_the_page_is_told_whether_decks_can_be_opened(
        ask: Ask, monkeypatch: pytest.MonkeyPatch, is_able: bool) -> None:
    monkeypatch.setattr(opener, "can_open", lambda: is_able)
    assert json.loads(ask("/api/meta", method="GET")[1])["openable"] is is_able


def test_the_page_carries_the_button_and_its_script(ask: Ask) -> None:
    page = ask("/", method="GET")[1]
    assert b'id="openBtn"' in page
    assert b"async function openDeck" in page
    assert ask("/open_deck.js", method="GET")[0] == 200


@pytest.mark.parametrize(("platform", "has_app", "is_able"), [
    ("darwin", True, True), ("darwin", False, False), ("linux", True, False), ("win32", True, False),
])
def test_decks_open_only_on_a_mac_with_powerpoint(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, platform: str, has_app: bool, is_able: bool) -> None:
    app = tmp_path / "Microsoft PowerPoint.app"
    if has_app:
        app.mkdir()
    monkeypatch.setattr(opener, "APP_PATH", app)
    monkeypatch.setattr(opener.sys, "platform", platform)
    assert opener.can_open() is is_able


def test_the_deck_is_handed_to_powerpoint(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    commands: list[list[str]] = []

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess:
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(opener.subprocess, "run", run)
    opener.open_deck(tmp_path / "talk.pptx")
    [command] = commands
    assert command[0] == "osascript"
    assert command[-1] == str(tmp_path / "talk.pptx")
    assert 'tell application "Microsoft PowerPoint"' in command and "open POSIX file (item 1 of argv)" in command
    # the path is the script's argument, never a part of the script
    assert all(str(tmp_path) not in part for part in command[:-1])


def test_a_mac_that_has_not_allowed_the_control_says_so(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    said = "execution error: Not authorized to send Apple events to Microsoft PowerPoint. (-1743)\n"
    monkeypatch.setattr(opener.subprocess, "run",
                        lambda command, **_: subprocess.CompletedProcess(command, 1, "", said))
    with pytest.raises(OSError, match="Automation"):
        opener.open_deck(tmp_path / "talk.pptx")


@pytest.mark.parametrize(("stderr", "reason"), [
    ("Unable to find application\n", "Unable to find application"), ("", "ended with code 1"),
])
def test_a_command_that_fails_raises_its_reason(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stderr: str, reason: str) -> None:
    monkeypatch.setattr(opener.subprocess, "run",
                        lambda command, **_: subprocess.CompletedProcess(command, 1, "", stderr))
    with pytest.raises(OSError, match=reason):
        opener.open_deck(tmp_path / "talk.pptx")


def test_a_command_that_hangs_raises_too(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def hang(command: list[str], **_: object) -> subprocess.CompletedProcess:
        raise subprocess.TimeoutExpired(command, opener.OPEN_TIMEOUT_S)

    monkeypatch.setattr(opener.subprocess, "run", hang)
    with pytest.raises(OSError, match="did not open"):
        opener.open_deck(tmp_path / "talk.pptx")
