"""A preview window keeps the project and the deck it looks at, whatever the server shows for a moment.

Run in a headless Chrome (skipped where there is none, or no node): one page holds the preview's frames at different
addresses, as the client does, and the server shows what it shows while a deck is written again, a project is left
out of the list, or the server is starting again. The window must be on the same project, deck and page afterwards.
Set PREVIEW_ASSETS to a folder of another version of the page's files to run the same scenes against it.
"""

from __future__ import annotations

import http.server
import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from pptx_live_preview import server as server_module
from pptx_live_preview import state as st
from pptx_live_preview.render import Rasterized
from pptx_live_preview.server import QuietThreadingHTTPServer, make_handler

NODE = shutil.which("node")
DRIVER = Path(__file__).parent / "chrome_frames.mjs"
CHROME = next((path for path in (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    shutil.which("google-chrome"), shutil.which("chromium")) if path and Path(path).is_file()), None)
DRIVER_TIMEOUT_S = 90
PAGES_PER_DECK = 5

# A scene starts a Chrome and waits for the page to settle between its steps: longer than the repo's 12 s of one test
pytestmark = [pytest.mark.release_only,
              pytest.mark.skipif(NODE is None or CHROME is None, reason="node and Chrome are needed"),
              pytest.mark.timeout(40)]

# The frames of the page, as the client keeps them: one for a project's address, one for the address with no project
ONLY_M = "/?only=m"
ANY = "/"
# The same project in a frame as wide as a desk's window: the bar of a narrow frame (the two above) wraps sooner
WIDE = "/?only=m&frame=wide"
WIDE_PX = 1300
LOOKING = "JSON.stringify({project: S.project, deck: S.active, page: S.page})"


def _fake_render(monkeypatch):
    def fake_to_pdf(pptx, work_dir, profile):
        work_dir.mkdir(parents=True, exist_ok=True)
        pdf = work_dir / "d.pdf"
        pdf.write_bytes(pptx.stem.encode())
        return pdf

    def fake_rasterize(pdf, work_dir, dpi):
        full, small = work_dir / "full", work_dir / "small"
        full.mkdir(parents=True, exist_ok=True)
        small.mkdir(parents=True, exist_ok=True)
        pages, thumbs = [], []
        for number in range(1, PAGES_PER_DECK + 1):
            pages.append(full / f"page-{number}.jpg")
            pages[-1].write_bytes(pdf.read_bytes() + str(number).encode())
            thumbs.append(small / f"thumb-{number}.jpg")
            thumbs[-1].write_bytes(b"small" + str(number).encode())
        return Rasterized(pages=pages, thumbs=thumbs)

    monkeypatch.setattr(st, "to_pdf", fake_to_pdf)
    monkeypatch.setattr(st, "rasterize", fake_rasterize)
    monkeypatch.setattr(st.notes_mod, "extract", lambda p: [])


class Scene:
    """The preview with three projects, and the page that holds its frames; `controls` change what the server shows."""

    def __init__(self, folder: Path, monkeypatch) -> None:
        assets = os.environ.get("PREVIEW_ASSETS")
        if assets:
            monkeypatch.setattr(server_module, "ASSETS", Path(assets))
        self.folder = folder
        self.offered: dict = {}
        for project, decks in {"m": ("a1", "report", "a3"), "s": ("b1",), "t": ("c1",)}.items():
            (folder / project).mkdir()
            for deck in decks:
                (folder / project / f"{deck}.pptx").write_bytes(b"x")
            self.offered[project] = (folder / project, [])
        self.board = st.Switchboard({name: st.DeckSet(offer[0]) for name, offer in self.offered.items()},
                                    first="m", discover=lambda: dict(self.offered))
        self.board.REDISCOVER_SECONDS = 0
        self.is_down = False
        handler = make_handler(self.board)

        class Flaky(handler):
            def do_GET(inner):  # noqa: N802
                # A server that is starting again gives its page and then answers what the page asks with a fault
                if self.is_down and inner.path.startswith(("/api/", "/events")):
                    inner.send_error(503)
                else:
                    super().do_GET()

        self.preview = QuietThreadingHTTPServer(("127.0.0.1", 0), Flaky)
        threading.Thread(target=self.preview.serve_forever, args=(0.02,), daemon=True).start()
        threading.Thread(target=st.watch, args=(self.board, 0.1), daemon=True).start()
        self.preview_url = f"http://localhost:{self.preview.server_address[1]}"
        self.controls = {
            "hide-report": lambda: self._move_report(hidden=True),
            "show-report": lambda: self._move_report(hidden=False),
            "leave-s-out": lambda: self._offer("s", False),
            "offer-s": lambda: self._offer("s", True),
            "default-m": lambda: self.board.select("m"),
            "server-down": lambda: setattr(self, "is_down", True),
            "server-up": lambda: setattr(self, "is_down", False),
        }
        self.page = self._serve_page()

    def _move_report(self, *, hidden: bool) -> None:
        shown, aside = self.folder / "m" / "report.pptx", self.folder / "m" / "report.aside"
        (shown.rename(aside) if hidden else aside.rename(shown))
        self.board.get("m").rescan_and_rerender(force=True)

    def _offer(self, project: str, is_offered: bool) -> None:
        if is_offered:
            self.offered[project] = (self.folder / project, [])
        else:
            self.offered.pop(project)
        self.board.projects()

    def _serve_page(self) -> str:
        scene = self
        html = "".join(f'<iframe src="{self.preview_url}{address}" style="width:45vw;height:90vh"></iframe>'
                       for address in (ONLY_M, ANY))
        html += f'<iframe src="{self.preview_url}{WIDE}" style="width:{WIDE_PX}px;height:90vh"></iframe>'

        class Page(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):  # noqa: N802
                name = self.path.removeprefix("/control/")
                if self.path.startswith("/control/") and name in scene.controls:
                    scene.controls[name]()
                    body = b"done"
                else:
                    body = html.encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.holder = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=self.holder.serve_forever, args=(0.02,), daemon=True).start()
        return f"http://localhost:{self.holder.server_address[1]}"

    def control(self, name: str) -> dict:
        return {"do": "get", "url": f"{self.page}/control/{name}"}

    def run(self, tmp_path: Path, steps: list[dict]) -> dict:
        scenario = tmp_path / "scenario.json"
        scenario.write_text(json.dumps({"page": self.page, "steps": steps}))
        done = subprocess.run([NODE, str(DRIVER), CHROME, str(scenario)], capture_output=True, text=True,
                              timeout=DRIVER_TIMEOUT_S, check=False)
        assert done.returncode == 0, done.stderr[-2000:]
        result = json.loads(done.stdout)
        assert result["failed"] is None, result["failed"]
        return {name: json.loads(value) for name, value in result["kept"].items()}

    def close(self) -> None:
        self.preview.shutdown()
        self.holder.shutdown()
        self.board.close()


@pytest.fixture
def scene(tmp_path, monkeypatch):
    _fake_render(monkeypatch)
    folder = tmp_path / "decks"
    folder.mkdir()
    made = Scene(folder, monkeypatch)
    yield made
    made.close()


def _ready(frame: str) -> dict:
    return {"do": "until", "frame": frame, "js": "typeof S !== 'undefined' && S.active !== null && !!S.details[S.active]"}


def _look(frame: str, name: str) -> dict:
    return {"do": "state", "frame": frame, "js": LOOKING, "as": name}


def test_a_deck_left_out_of_the_list_for_a_moment_is_still_the_window_s_deck(scene, tmp_path):
    """A report written again can be gone from the list for a moment: the window comes back to it, at its page."""
    seen = scene.run(tmp_path, [
        _ready(ONLY_M),
        {"do": "eval", "frame": ONLY_M, "js": "selectDeck('report').then(() => setPage(3, {scroll: true}))"},
        {"do": "until", "frame": ONLY_M, "js": "S.active === 'report' && S.page === 3"},
        scene.control("hide-report"),
        {"do": "until", "frame": ONLY_M, "js": "S.decks.length === 2"},
        _look(ONLY_M, "while_gone"),
        scene.control("show-report"),
        {"do": "until", "frame": ONLY_M, "js": "S.decks.length === 3 && !!S.details.report"},
        _look(ONLY_M, "back"),
    ])
    assert seen["while_gone"] == {"project": "m", "deck": "report", "page": 3}
    assert seen["back"] == {"project": "m", "deck": "report", "page": 3}


# What the picker and the stage show: the name on the button, the mark beside it, every row of the menu with the one the
# window is on, the page count, the words over the stage and how many pages are drawn, and the height of the top bar
PICKER = """JSON.stringify({deck: S.active, name: $('deckName').textContent, dot: !$('deckDot').hidden,
  mark: $('deckMark').hidden ? '' : $('deckMark').textContent, title: $('pickerBtn').title,
  rows: [...document.querySelectorAll('#pickerMenu .row')].map((row) => ({
    deck: row.dataset.deck, on: row.classList.contains('active'), rebuilding: row.classList.contains('rebuilding'),
    text: row.textContent})),
  total: $('pageTotal').textContent, said: $('errorBox').hidden ? '' : $('errorBox').textContent,
  drawn: $('pages').children.length, page: S.page, bar: $('bar').getBoundingClientRect().height})"""


def _picker(frame: str, name: str) -> dict:
    return {"do": "state", "frame": frame, "js": PICKER, "as": name}


def _write_again(scene, frame: str, tag: str) -> list[dict]:
    """The steps in which `frame`'s deck leaves the list and comes back, each state kept as `<tag>_<when>`."""
    return [
        _ready(frame),
        {"do": "eval", "frame": frame, "js": "selectDeck('report').then(() => setPage(3, {scroll: true}))"},
        {"do": "until", "frame": frame, "js": "S.active === 'report' && S.page === 3"},
        {"do": "wait", "ms": 300},
        _picker(frame, f"{tag}_before"),
        scene.control("hide-report"),
        {"do": "until", "frame": frame, "js": "S.decks.length === 2"},
        {"do": "wait", "ms": 300},
        _picker(frame, f"{tag}_gone"),
        scene.control("show-report"),
        {"do": "until", "frame": frame, "js": "S.decks.length === 3 && !!S.details.report"},
        {"do": "wait", "ms": 300},
        _picker(frame, f"{tag}_back"),
    ]


def test_the_picker_keeps_the_deck_the_window_is_on_while_the_list_lacks_it(scene, tmp_path, capsys):
    """The window's deck, gone from the list while it is written again, stays chosen in the picker with a mark."""
    seen = scene.run(tmp_path, _write_again(scene, ONLY_M, "m"))
    order = [row["deck"] for row in seen["m_before"]["rows"]]
    assert sorted(order) == ["a1", "a3", "report"]
    assert seen["m_before"]["name"] == "report" and seen["m_before"]["mark"] == ""

    gone = seen["m_gone"]
    assert gone["name"] == "report" and gone["dot"], gone
    assert gone["title"] == "rebuilding", "a narrow bar leaves the word out, and the button says it"
    assert [row["deck"] for row in gone["rows"]] == order, "the deck keeps its place in the rows"
    assert [row["deck"] for row in gone["rows"] if row["on"]] == ["report"]
    assert [row["deck"] for row in gone["rows"] if row["rebuilding"]] == ["report"]
    assert "rebuilding" in next(row["text"] for row in gone["rows"] if row["deck"] == "report")

    back = seen["m_back"]
    assert back["name"] == "report" and back["mark"] == "" and back["title"] == ""
    assert [row["deck"] for row in back["rows"]] == order
    assert not any(row["rebuilding"] for row in back["rows"])
    assert "reason=user-" not in capsys.readouterr().err, "no move is told as the person's while nobody pressed"


def test_the_stage_keeps_what_was_read_of_the_deck_while_the_list_lacks_it(scene, tmp_path):
    """Pages, their count and the page the window is at stay, and nothing asks the person to choose another deck."""
    seen = scene.run(tmp_path, _write_again(scene, ONLY_M, "m"))
    before, gone, back = seen["m_before"], seen["m_gone"], seen["m_back"]
    assert before["total"] == f"/ {PAGES_PER_DECK}" and before["drawn"] == PAGES_PER_DECK
    for kept in (gone, back):
        assert kept["total"] == before["total"] and kept["drawn"] == before["drawn"], kept
        assert kept["page"] == 3 and kept["said"] == "", kept


def test_the_top_bar_is_one_row_high_whether_the_deck_is_in_the_list_or_not(scene, tmp_path):
    """The mark must not wrap the bar: in a narrow frame the word is left out, in a wide one it fits.

    The narrow frame is the one with the project field (ANY), whose bar is the first to run out of room."""
    seen = scene.run(tmp_path, _write_again(scene, ANY, "narrow") + _write_again(scene, WIDE, "wide"))
    for tag in ("narrow", "wide"):
        bars = {when: seen[f"{tag}_{when}"]["bar"] for when in ("before", "gone", "back")}
        assert bars["gone"] == bars["before"] == bars["back"], (tag, bars)
    assert seen["wide_gone"]["mark"] == "rebuilding", "a wide bar says the word"


def test_a_window_reloaded_while_its_project_is_not_listed_keeps_the_project(scene, tmp_path):
    """The list can lack a project for a moment: a window that is made again then must not take the default one."""
    seen = scene.run(tmp_path, [
        _ready(ANY),
        {"do": "eval", "frame": ANY, "js": "$('projectSelect').value = 's'; $('projectSelect').onchange()"},
        {"do": "until", "frame": ANY, "js": "S.project === 's' && S.active === 'b1' && !!S.details.b1"},
        scene.control("default-m"),
        scene.control("leave-s-out"),
        {"do": "reload", "frame": ANY},
        {"do": "until", "frame": ANY, "js": "typeof S !== 'undefined' && S.listed === true"},
        _look(ANY, "while_left_out"),
        scene.control("offer-s"),
        {"do": "until", "frame": ANY, "js": "S.active === 'b1' && !!S.details.b1", "timeoutMs": 8000},
        _look(ANY, "back"),
    ])
    assert seen["while_left_out"]["project"] == "s", seen
    assert seen["back"]["project"] == "s" and seen["back"]["deck"] == "b1", seen


def test_a_window_made_again_while_the_server_is_starting_keeps_its_project(scene, tmp_path):
    """A server that answers with a fault gives no list of projects: the window waits for it, and does not take the default."""
    seen = scene.run(tmp_path, [
        _ready(ANY),
        {"do": "eval", "frame": ANY, "js": "$('projectSelect').value = 't'; $('projectSelect').onchange()"},
        {"do": "until", "frame": ANY, "js": "S.project === 't' && S.active === 'c1' && !!S.details.c1"},
        scene.control("default-m"),
        scene.control("server-down"),
        {"do": "reload", "frame": ANY},
        {"do": "wait", "ms": 2500},
        scene.control("server-up"),
        {"do": "until", "frame": ANY, "js": "typeof S !== 'undefined' && S.active !== null && !!S.details[S.active]", "timeoutMs": 15000},
        _look(ANY, "back"),
    ])
    assert seen["back"]["project"] == "t" and seen["back"]["deck"] == "c1", seen


def _opened_again(frame: str, *, forgetting: bool) -> list[dict]:
    """The steps that make `frame` again while its deck is out of the list; `forgetting` also empties the window's memory."""
    forget = "sessionStorage.clear(); localStorage.clear(); " if forgetting else ""
    return [
        {"do": "eval", "frame": frame, "js": f"{forget}window.__before_reload = true"},
        {"do": "reload", "frame": frame},
        {"do": "until", "frame": frame, "js": "!window.__before_reload && S.listed === true && S.active !== null",
         "timeoutMs": 8000},
        {"do": "wait", "ms": 300},
    ]


def _chosen_lines(err: str) -> list[str]:
    return [line for line in err.splitlines() if "choice move reason=first-deck" in line]


def test_a_window_made_again_while_its_deck_is_out_of_the_list_keeps_the_deck_it_remembers(scene, tmp_path, capsys):
    """The window remembers its deck: it takes it though the list lacks it, and draws it as it is back."""
    seen = scene.run(tmp_path, [
        _ready(WIDE),
        {"do": "eval", "frame": WIDE, "js": "selectDeck('report')"},
        {"do": "until", "frame": WIDE, "js": "S.active === 'report' && !!S.details.report"},
        scene.control("hide-report"),
        {"do": "until", "frame": WIDE, "js": "S.decks.length === 2"},
        *_opened_again(WIDE, forgetting=False),
        _picker(WIDE, "gone"),
        scene.control("show-report"),
        {"do": "until", "frame": WIDE, "js": "S.decks.length === 3 && !!S.details.report"},
        {"do": "wait", "ms": 300},
        _picker(WIDE, "back"),
    ])
    gone = seen["gone"]
    assert gone["name"] == "report" and gone["mark"] == "rebuilding", gone
    assert [row["deck"] for row in gone["rows"] if row["on"] and row["rebuilding"]] == ["report"], gone
    last = _chosen_lines(capsys.readouterr().err)[-1]
    assert 'via="window-memory"' in last and '->"report"' in last, last
    assert seen["back"]["name"] == "report" and seen["back"]["mark"] == ""
    assert not any(row["rebuilding"] for row in seen["back"]["rows"])
    assert seen["back"]["drawn"] == PAGES_PER_DECK


def test_a_window_with_no_memory_takes_the_deck_the_server_opened_last_though_the_list_lacks_it(scene, tmp_path, capsys):
    """A window made new has nothing of its own: the deck the server remembers is its start, listed or not."""
    seen = scene.run(tmp_path, [
        _ready(WIDE),
        {"do": "eval", "frame": WIDE, "js": "selectDeck('report')"},
        {"do": "until", "frame": WIDE, "js": "S.active === 'report' && !!S.details.report"},
        {"do": "wait", "ms": 500},
        scene.control("hide-report"),
        {"do": "until", "frame": WIDE, "js": "S.decks.length === 2"},
        *_opened_again(WIDE, forgetting=True),
        _picker(WIDE, "gone"),
    ])
    gone = seen["gone"]
    assert gone["name"] == "report" and gone["mark"] == "rebuilding", gone
    assert "This deck is not in the list now" in gone["said"], gone
    last = _chosen_lines(capsys.readouterr().err)[-1]
    assert 'via="server-opened"' in last and '->"report"' in last, last


def test_a_window_no_one_remembers_starts_on_the_newest_deck(scene, tmp_path, capsys):
    """Only a window that neither it nor the server has a deck for takes the newest one."""
    scene.run(tmp_path, [_ready(ONLY_M), _ready(WIDE)])
    lines = _chosen_lines(capsys.readouterr().err)
    assert lines and all('via="newest"' in line for line in lines), lines
