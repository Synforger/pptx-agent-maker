"""HTTP surface: one handler for both the single-deck and folder cases.

画像の URL は中身の hash そのものなので、同じ URL が別の絵を指すことがない。
版番号を URL に足す仕掛けは不要で、ブラウザの永続キャッシュに預けきれる。
"""

from __future__ import annotations

import json
import re
import sys
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import opener
from .allowed_hosts import load_allowed_hosts
from .editor import Editor
from .page_moves import PageMoves
from .reason_text import without_paths
from .request_guard import refusal
from .series import series_of
from .state import DeckSet, Nothing, Opened

ASSETS = Path(__file__).parent / "assets"

# 画像名はキャッシュが付けた 16 桁の hash に限る (= 経路をまたぐ細工を弾く)
_HASH_RE = re.compile(r"^[0-9a-f]{16}$")

# 変化通知は Condition 経由で即時に飛ぶので、ここは「切れた接続にいつ気付くか」
# だけを決める。短くするとモバイルの無線が一度も休めず、閲覧しているだけで
# 電池と通信を食い続ける。
SSE_PING_SECONDS = 20.0
# A page that names a project the list lacks looks for it again this often (= it comes back to its project soon after
# the project is listed again, not after a keep-alive).
UNLISTED_RECHECK_SECONDS = 2.0

# The paths that change something, besides /api/refresh: they take POST only.
OPENED_PREFIX = "/api/opened/"
SELECT_PREFIX = "/api/projects/select/"
# A window tells here that it changed the project or the deck it looks at (= one line in the log, nothing else).
MOVED_PATH = "/api/moved"
CHANGE_PREFIXES = (OPENED_PREFIX, SELECT_PREFIX, MOVED_PATH)
# The path that moves a deck's pages. It is there only when the preview was started with an editor.
MOVES_PATH = re.compile(r"/api/decks/([^/]+)/moves")
# The path that opens a deck on the server's machine. It is there only where `opener.can_open()` is true.
OPEN_PATH = re.compile(r"/api/decks/([^/]+)/open")
# The only body the server reads is the moves made while editing a deck: this holds well over a thousand of them.
BODY_MAX_BYTES = 16 * 1024
NOT_LISTED = ("the project this page names is not listed now — check the name in the address, "
              "or choose again on the preview's own page")

_CONTENT_TYPES = {
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
}
ASSET_PATHS = ("/app.css", "/app.js", "/window_view.js", "/window_moves.js", "/series_follow.js", "/deck_label.js",
               "/picker_rows.js", "/page_move.js", "/open_deck.js")
# The page's files, in the order they are folded into it.
_PAGE_ASSETS = (
    ('<link rel="stylesheet" href="./app.css">', "app.css", "<style>\n%s\n</style>"),
    ('<script src="./window_view.js"></script>', "window_view.js", "<script>\n%s\n</script>"),
    ('<script src="./window_moves.js"></script>', "window_moves.js", "<script>\n%s\n</script>"),
    ('<script src="./series_follow.js"></script>', "series_follow.js", "<script>\n%s\n</script>"),
    ('<script src="./deck_label.js"></script>', "deck_label.js", "<script>\n%s\n</script>"),
    ('<script src="./picker_rows.js"></script>', "picker_rows.js", "<script>\n%s\n</script>"),
    ('<script src="./page_move.js"></script>', "page_move.js", "<script>\n%s\n</script>"),
    ('<script src="./open_deck.js"></script>', "open_deck.js", "<script>\n%s\n</script>"),
    ('<script src="./app.js"></script>', "app.js", "<script>\n%s\n</script>"),
)


class QuietThreadingHTTPServer(ThreadingHTTPServer):
    """Drop the traceback spam from clients that vanish mid-request.

    ブラウザのタブを閉じる / モバイルがスリープするだけで event stream の接続は
    切れる。socketserver は本ハンドラに入る前の受信で例外を出すため、ハンドラ側の
    try/except では捕まえられず、正常運用でログがトレースバックで埋まる。
    """

    def handle_error(self, request, client_address):  # noqa: D102
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)


def _moves(body: bytes) -> list[tuple[int, int]] | None:
    """The moves a request names, or None unless it is a list of [source, target], whole numbers from 0."""
    try:
        said = json.loads(body)
    except ValueError:
        return None
    moves = said.get("moves") if isinstance(said, dict) else None
    if not isinstance(moves, list) or not moves:
        return None
    for move in moves:
        if not isinstance(move, list) or len(move) != 2:
            return None
        if not all(type(number) is int and number >= 0 for number in move):
            return None
    return [(source, target) for source, target in moves]


# The longest a value of a move may be in the log (= a name or an address a page made up must not fill a line).
MOVE_VALUE_MAX_CHARS = 120


def _spelled(value) -> str:
    """A value of a move as one token of the log line: JSON, cut short, so a name cannot break the line."""
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= MOVE_VALUE_MAX_CHARS else text[:MOVE_VALUE_MAX_CHARS - 1] + "…"


def moved_line(body: bytes, who: str) -> str | None:
    """The log line for a window's report that it changed what it looks at, or None when the body is not one.

    The line has the form of the `choice` lines beside it: `choice move reason=… via=… project=<from>-><to>
    deck=<from>-><to> frame=… by=…`.
    """
    try:
        said = json.loads(body)
    except ValueError:
        return None
    if not isinstance(said, dict):
        return None
    before, after = said.get("from"), said.get("to")
    if not isinstance(before, dict) or not isinstance(after, dict) or not isinstance(said.get("reason"), str):
        return None
    return (f"{time.strftime('%Y-%m-%d %H:%M:%S')} choice move reason={said['reason'][:40]} "
            f"via={_spelled(said.get('via'))} "
            f"project={_spelled(before.get('project'))}->{_spelled(after.get('project'))} "
            f"deck={_spelled(before.get('deck'))}->{_spelled(after.get('deck'))} "
            f"frame={_spelled(said.get('frame'))} by={who}")


def make_handler(deckset: DeckSet, editor: Editor | None = None):
    moves = None if editor is None else PageMoves(editor)
    # 最後に開いた物の覚え (= 束ねて見る時は切り替え盤が持ち、1 案件の時はここで持つ)
    opened = getattr(deckset, "opened", None) or Opened()
    board = deckset if hasattr(deckset, "projects") else None
    not_listed = Nothing()
    not_listed.set_problem(NOT_LISTED, ())

    def resolve(query: dict) -> tuple[DeckSet, str, str | None]:
        """The decks this request is about, and the name they are remembered under.

        ⚠ **どの案件を見るかは画面ごと。**server 全体で 1 つにしていた間は、発表用に 1 案件へ
        絞った画面も、別の端末で案件を替えると一緒に替わった (= 発表中の画面に別の会社の
        資料が出る)。画面は問い合わせのたびに `p` で案件を名乗る。名乗らなければ既定の案件。

        The third value is the name asked for when it is not listed. Such a page is never given the
        default project.
        """
        if board is None:
            return deckset, str(deckset.source), None
        wanted = (query.get("p") or [None])[0]
        names = board.projects()
        unlisted = wanted if wanted is not None and wanted not in names else None
        if board.project is None:  # 案件が 1 つも無い間は、空の画面と理由の帯
            return board.get(None), Nothing.TITLE, unlisted
        if unlisted is not None:
            return not_listed, Nothing.TITLE, unlisted
        name = board.project if wanted is None else wanted
        return board.get(name), name, None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        # ---- plumbing ----------------------------------------------------

        def _send(self, code, ctype, body: bytes, cache: str = "no-store",
                  allow: str | None = None):
            self.send_response(code)
            if allow:
                self.send_header("Allow", allow)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(body)

        def end_headers(self) -> None:
            # Here and not in `_send`: the event stream and the answers of the standard library pass here too.
            self.send_header("X-Content-Type-Options", "nosniff")
            super().end_headers()

        def _json(self, payload, code: int = 200):
            self._send(code, "application/json", json.dumps(payload).encode())

        def _not_found(self):
            self._send(404, "text/plain", b"not found")

        def _asset(self, name: str):
            path = ASSETS / name
            if not path.is_file():
                self._not_found()
                return
            self._send(200, _CONTENT_TYPES.get(path.suffix, "application/octet-stream"),
                       path.read_bytes())

        def _index(self):
            """Serve the page with its stylesheet and script folded in.

            資産を別 file で引かせると、別の住所の下に相乗りで配信されたとき
            (= tailscale serve の /pptx など) 末尾スラッシュ無しで開かれた瞬間に
            親の住所へ取りに行き、隣のサービスに当たって無地の画面になる。
            埋め込んでしまえば住所の形に関係なく必ず揃う。個別の URL は
            開発時に単体で見るために残してある。
            """
            html = (ASSETS / "index.html").read_text(encoding="utf-8")
            for tag, name, wrap in _PAGE_ASSETS:
                asset = ASSETS / name
                if tag in html and asset.is_file():
                    html = html.replace(tag, wrap % asset.read_text(encoding="utf-8"))
            self._send(200, "text/html; charset=utf-8", html.encode())

        def _image(self, kind: str, deck_name: str, file_name: str):
            page_hash = file_name.removesuffix(".jpg")
            if not _HASH_RE.match(page_hash):
                self._not_found()
                return
            deck = self.ds.deck(urllib.parse.unquote(deck_name))
            if deck is None:
                self._not_found()
                return
            img = (deck.cache.thumb_path(page_hash) if kind == "thumbs"
                   else deck.cache.page_path(page_hash))
            if not img.is_file():
                self._not_found()
                return
            # URL は中身の hash なので、同じ URL の中身は未来永劫変わらない。
            self._send(200, "image/jpeg", img.read_bytes(),
                       cache="private, max-age=31536000, immutable")

        # ---- routing -----------------------------------------------------

        def _is_refused(self, *, is_change: bool) -> bool:
            """Answer 403 and say so, for a request that is not to be served."""
            reason = refusal(
                self.headers.get_all("Host", []), self.headers.get_all("Origin", []),
                self.headers.get_all("Sec-Fetch-Site", []),
                is_change=is_change, allowed_names=load_allowed_hosts)
            if reason is None:
                return False
            self._send(403, "text/plain; charset=utf-8", reason.encode())
            return True

        def do_GET(self) -> None:  # noqa: N802
            # Before `resolve`: naming a project already starts drawing it.
            if self._is_refused(is_change=False):
                return
            path, _, query = self.path.partition("?")
            if path == "/api/refresh" or path.startswith(CHANGE_PREFIXES):
                self._send(405, "text/plain", b"use POST", allow="POST")
                return
            if moves is not None and MOVES_PATH.fullmatch(path):
                self._send(405, "text/plain", b"use POST", allow="POST")
                return
            if OPEN_PATH.fullmatch(path) and opener.can_open():
                self._send(405, "text/plain", b"use POST", allow="POST")
                return
            asked = urllib.parse.parse_qs(query, keep_blank_values=True)
            self.ds, self.key, self.unlisted = resolve(asked)

            if path == "/":
                self._index()
            elif path in ASSET_PATHS:
                self._asset(path.lstrip("/"))
            elif path == "/api/meta":
                self._meta((asked.get("deck") or [""])[0])
            elif path == "/api/decks":
                self._json(self._listed())
            elif path == "/api/projects":
                self._projects()
            elif path == "/api/opened":
                self._json({"deck": opened.deck(self.key)})
            elif path == "/events":
                self._serve_events()
            elif path.startswith("/api/decks/"):
                self._deck_route(path[len("/api/decks/"):])
            elif path.startswith("/api/pages/") or path.startswith("/api/thumbs/"):
                kind = "pages" if path.startswith("/api/pages/") else "thumbs"
                rest = path[len(f"/api/{kind}/"):]
                if "/" not in rest:
                    self._not_found()
                    return
                deck_name, _, file_name = rest.partition("/")
                self._image(kind, deck_name, file_name)
            else:
                self._not_found()

        def do_POST(self) -> None:  # noqa: N802
            # Read before any answer: closing a socket with bytes left in it resets it, and the answer is lost.
            body = self._body()
            if self._is_refused(is_change=True):
                return
            path, _, query = self.path.partition("?")
            self.ds, self.key, self.unlisted = resolve(
                urllib.parse.parse_qs(query, keep_blank_values=True))
            if path == "/api/refresh":
                self._refresh()
            elif path.startswith(OPENED_PREFIX):
                self._remember(urllib.parse.unquote(path[len(OPENED_PREFIX):]))
            elif path.startswith(SELECT_PREFIX):
                self._select(urllib.parse.unquote(path[len(SELECT_PREFIX):]))
            elif path == MOVED_PATH:
                self._note_move(body)
            elif moves is not None and (found := MOVES_PATH.fullmatch(path)):
                self._move(urllib.parse.unquote(found[1]), body)
            elif (found := OPEN_PATH.fullmatch(path)) and opener.can_open():
                self._open(urllib.parse.unquote(found[1]))
            else:
                self._not_found()

        def _listed(self) -> list[dict]:
            """The decks of the list, each with the key its versions share (= a window follows a deck by it)."""
            listed = []
            for summary in self.ds.summaries():
                deck = self.ds.deck(summary["name"])
                key = None if deck is None or deck.is_album else series_of(deck.pptx, deck.outline, editor)
                listed.append({**summary, "series": key})
            return listed

        def _deck_route(self, rest: str):
            parts = [urllib.parse.unquote(p) for p in rest.split("/") if p]
            if not parts:
                self._not_found()
                return
            deck = self.ds.deck(parts[0])
            if deck is None:
                self._not_found()
                return
            if len(parts) == 1:
                # Asked before the pages are read: a move that is over by now has had its deck drawn.
                is_moving = moves is not None and moves.is_running(deck)
                self._json({**deck.detail(), "moving": is_moving})
                return
            self._not_found()

        def _meta(self, deck_name: str):
            """What the page shows around the decks. `editable` speaks of the deck the request names."""
            deck = self.ds.deck(deck_name)
            # 束ねて見る時の題は表示名 (= folder 名には会社の名前が入りうる。タブの題にも出る)
            self._json({"title": self.key if board else self.ds.title,
                        "folder": self.ds.is_folder,
                        "problem": without_paths(getattr(self.ds, "problem", None)),
                        "editable": moves is not None and deck is not None and moves.is_editable(deck),
                        "openable": opener.can_open()})

        def _body(self) -> bytes:
            """The request's body; nothing when it gives no length, or one too long to be for this server."""
            length = self.headers.get("Content-Length", "")
            if not length.isdecimal() or int(length) > BODY_MAX_BYTES:
                return b""
            return self.rfile.read(int(length))

        def _move(self, deck_name: str, body: bytes):
            """Move pages and answer once the deck has been written; the page hears of the drawing by itself."""
            deck = self.ds.deck(deck_name)
            if deck is None or not moves.is_editable(deck):
                self._json({"error": "the pages of this deck cannot be moved"}, code=404)
                return
            asked = _moves(body)
            if asked is None:
                self._json({"error": 'send {"moves": [[source, target], ...]}, positions counted from 0'}, code=400)
                return
            try:
                is_moved = moves.move(self.ds, deck, asked)
            except ValueError as error:
                self._json({"error": without_paths(str(error))}, code=422)
                return
            except Exception:  # a fault of the editor is told on the page too, not left as a dropped connection
                traceback.print_exc()
                self._json({"error": "the move failed; the preview's log says why"}, code=500)
                return
            if not is_moved:
                self._json({"error": "an earlier move of this deck is still being rebuilt"}, code=409)
                return
            self._json({"ok": True})

        def _open(self, deck_name: str) -> None:
            """Open a deck in PowerPoint. The page gives a name only; the file is the listed deck's."""
            deck = self.ds.deck(deck_name)
            if deck is None:
                self._json({"error": "this deck is not listed now"}, code=404)
                return
            if deck.is_album or not deck.pptx.is_file():
                self._json({"error": "there is no .pptx of this deck to open"}, code=409)
                return
            try:
                opener.open_deck(deck.pptx)
            except OSError as error:
                traceback.print_exc()
                self._json({"error": without_paths(str(error))}, code=500)
                return
            self.send_response(204)
            self.end_headers()

        def _projects(self):
            # 案件を束ねて見ている時だけ在る (= 1 案件の起動では 404、画面は選ぶ欄を出さない)
            if not hasattr(deckset, "projects"):
                self._not_found()
                return
            names = board.projects()
            # 読めなかった案件も欄に残し、印を付ける (= 黙って消すと「デッキが消えた」に見える)
            self._json({"projects": names, "active": board.project,
                        "problems": {name: without_paths(why) for name, why in board.problems().items()}})

        def _select(self, name: str):
            if board is None or name not in board.projects():
                self._not_found()
                return
            # 既定の案件を替えて覚える (= 名乗らずに開いた画面と、次の起動がここから始まる)。
            # 描くのは `get` が裏で始める (= 描けた順に SSE が届く)
            board.select(name)
            self._note_choice("project", name)
            board.get(name)
            self._json({"ok": True, "active": name}, code=202)

        def _remember(self, deck: str):
            if self.ds.deck(deck) is None:
                self._not_found()
                return
            opened.remember_deck(self.key, deck)
            self._note_choice("opened", deck)
            self._json({"ok": True})

        def _note_move(self, body: bytes) -> None:
            """Write the line for a window's change of project or deck. Nothing is changed by it."""
            line = moved_line(body, self._who())
            if line is None:
                self._json({"error": "send the reason, and the project and deck before and after"}, code=400)
                return
            print(line, file=sys.stderr, flush=True)
            self.send_response(204)
            self.end_headers()

        def _who(self) -> str:
            """What asked: a headless browser (= a tab drove it) or a browser."""
            return "headless" if "Headless" in (self.headers.get("User-Agent") or "") else "browser"

        def _note_choice(self, kind: str, name: str) -> None:
            """One line in the log for each choice a window makes that a window opened later starts from.

            Where a window came back on another deck than the one it had, these lines say which window chose what and
            when: a browser, or a headless one that a tab drove.
            """
            print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} choice {kind} project={self.key} name={name} by={self._who()}",
                  file=sys.stderr, flush=True)

        def _refresh(self):
            # 手動の再描画だけがキャッシュを無視する (= 中身が同じでも焼き直す)。
            self.ds.request_rebuild()
            self._json({"ok": True}, code=202)

        def _serve_events(self):
            # 変化は Condition の notify で即時に流れる。ループが回るのは
            # 「変化があった」か「keep-alive の時刻が来た」時だけで、待機中は
            # 一切通信しない (= モバイルの無線と電池への配慮)。
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            last = -1
            try:
                while True:
                    with self.ds.cond:
                        if self.ds.version == last:
                            self.ds.cond.wait(timeout=SSE_PING_SECONDS if self.unlisted is None
                                              else UNLISTED_RECHECK_SECONDS)
                        cur = self.ds.version
                    if self.unlisted is not None and self.unlisted in board.projects():
                        # The keep-alive header above would hold the socket open after the return.
                        # Closed, the browser connects again and is then given the project.
                        self.close_connection = True
                        return
                    if cur != last:
                        last = cur
                        self.wfile.write(f"data: {cur}\n\n".encode())
                    else:
                        self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                return

    return Handler
