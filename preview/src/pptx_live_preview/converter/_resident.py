"""The conversion that keeps one soffice running between conversions and asks it for each one."""

from __future__ import annotations

import atexit
import fcntl
import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from pathlib import Path

from pptx_live_preview.converter._converter import Converter
from pptx_live_preview.render import (_HOLDER, _RUNNING, RenderError, _orphaned, _stop_groups, conversion_deadline,
                                      font_rows, new_font_rows, soffice_bin, soffice_environment,
                                      write_font_substitutions)

#: The user profile the resident soffice lives on, beside the profiles the spawned ones are lent.
PROFILE_NAME = "profile-resident"
#: How long soffice may sit with no conversion before it ends and gives its memory back. Conversions come in
#: bursts (a save, a move, the refresh button); ten minutes carries soffice over the pauses of a working session.
IDLE_SECONDS = 600.0
#: How many conversions one soffice does before it ends and the next conversion starts a fresh one, so that a
#: soffice that grows with every deck is not kept for ever.
CONVERSIONS_PER_START = 200
#: How long a start may take before the resident is given up (= a cold profile on a busy machine takes tens of seconds).
START_SECONDS = 120.0
#: How often a start looks for the socket, and how often a connection is tried again while the socket is being made.
POLL_SECONDS = 0.05
CONNECT_TRIES = 40
#: How much of soffice's own words are told when it ends before it is listening.
LOG_TAIL_BYTES = 400

#: The longest path a unix socket can be bound to (= `sun_path` is 104 bytes on macOS and 108 on Linux, one of them
#: the end of the string). ⚠ The socket stands beside the profile, under the cache the preview was given, because a
#: preview told where to keep its files writes nowhere else; where that path is longer, there is no resident soffice.
SOCKET_PATH_LIMIT = 100
#: The script soffice runs, and the name it is run by.
SCRIPT_FILE = Path(__file__).parent / "_internal" / "soffice_server.py"
SCRIPT_URL = f"vnd.sun.star.script:{SCRIPT_FILE.name}$serve?language=Python&location=user"
#: The names the script reads its settings by (= the same strings as in the script, which imports nothing).
SOCKET_VARIABLE = "PPTX_LIVE_PREVIEW_SOCKET"
OWNER_VARIABLE = "PPTX_LIVE_PREVIEW_OWNER"
IDLE_VARIABLE = "PPTX_LIVE_PREVIEW_IDLE_SECONDS"
CONVERSIONS_VARIABLE = "PPTX_LIVE_PREVIEW_CONVERSIONS"


class _Unavailable(Exception):
    """A resident soffice cannot be had here, and the conversion goes to the fallback."""


class _Busy(_Unavailable):
    """Another process holds the resident profile now: this conversion goes to the fallback, the next asks again."""


class Resident:
    """One soffice kept running, asked for each conversion over a unix socket, one conversion after another.

    The first conversion starts it; it ends when it has been idle for `idle_seconds`, when it has done
    `conversions_per_start` conversions, when the preview that started it has gone, or when the preview stops its
    conversions to start again. A conversion past its deadline stops it too, and the next one starts a fresh one.

    ⚠ **It holds its profile's lock for as long as it runs**, as a spawned soffice does for a conversion, so that no
    other process lends the profile. It is one soffice, so the decks of a folder wait for one another here where
    `Spawned` runs `MAX_RENDER_WORKERS` of them side by side; a conversion takes a fraction of what it took with
    the start-up, so the wait is shorter than the start-up it saves.

    Where it cannot be had (= soffice cannot run the script, the socket path is too long), the conversion and every
    later one goes to `fallback`, and one line says why. While another process holds the profile, each conversion goes
    to `fallback` and the next one asks for the resident again: one line when it begins, one when the resident is back.
    """

    def __init__(self, fallback: Converter, *, idle_seconds: float = IDLE_SECONDS,
                 conversions_per_start: int = CONVERSIONS_PER_START) -> None:
        self.fallback = fallback
        self.idle_seconds = idle_seconds
        self.conversions_per_start = conversions_per_start
        self._turn = threading.Lock()
        self._session: _Session | None = None
        self._unavailable: str | None = None
        self._busy_conversions = 0
        self._is_stopped_at_exit = False

    @property
    def process_id(self) -> int | None:
        """The process group of the soffice that is running now, or None."""
        session = self._session
        return session.process.pid if session is not None and session.is_running() else None

    def convert(self, decks: Sequence[Path], work_dir: Path, profile: Path) -> list[Path]:
        with self._turn:
            if self._unavailable is None:
                try:
                    self._learn_fonts(profile.parent / PROFILE_NAME, decks)
                    pdfs = [self._convert_one(deck, work_dir, profile) for deck in decks]
                except _Busy as reason:
                    self._tell_busy(reason, len(decks))
                except _Unavailable as reason:
                    self._unavailable = str(reason)
                    print(f"resident soffice not available ({reason}); every deck is converted by a soffice of its own",
                          file=sys.stderr)
                else:
                    self._tell_back()
                    return pdfs
        return self.fallback.convert(decks, work_dir, profile)

    def stop(self) -> None:
        """End the running soffice, if any."""
        with self._turn:
            self._stop_session()

    def _stop_at_exit(self) -> None:
        """End the running soffice as the preview ends, without waiting for a conversion in the middle of its work."""
        self._stop_session()

    def _tell_busy(self, reason: _Busy, deck_count: int) -> None:
        """Say once, as a profile gets held, that its conversions go to the fallback until it is let go."""
        if self._busy_conversions == 0:
            print(f"resident soffice busy ({reason}); each deck is converted by a soffice of its own until it is let go",
                  file=sys.stderr)
        self._busy_conversions += deck_count

    def _tell_back(self) -> None:
        """Say once, as the resident answers again, how many conversions the fallback made while it was held."""
        if self._busy_conversions:
            print(f"resident soffice is back after {self._busy_conversions} conversions made by a soffice of its own",
                  file=sys.stderr)
            self._busy_conversions = 0

    def _convert_one(self, deck: Path, work_dir: Path, profile: Path) -> Path:
        pdf = work_dir / f"{deck.stem}.pdf"
        deadline = conversion_deadline([deck])
        for attempt in (1, 2):
            session = self._session_on(profile.parent / PROFILE_NAME)
            try:
                answer = session.ask(deck, pdf, deadline)
            except TimeoutError:
                self._stop_session()
                raise RenderError(f"soffice did not finish within {deadline:.0f} s and was stopped") from None
            except OSError:  # it ended by itself, or was stopped, between the check and the question
                was_fresh = session.conversions == 0
                self._stop_session()
                if was_fresh or attempt == 2:
                    raise _Unavailable("the soffice stopped answering") from None
                continue
            session.conversions += 1
            session.hold_until(time.time() + self.idle_seconds + deadline)
            if answer != "ok":
                raise RenderError("soffice failed: " + answer.removeprefix("error "))
            if not pdf.exists():
                raise RenderError(f"expected pdf not produced: {pdf}")
            return pdf
        raise AssertionError("unreachable")

    def _learn_fonts(self, profile: Path, decks: Sequence[Path]) -> None:
        """Put the typefaces `decks` name, when the profile has not met them, into its replacement table.

        soffice reads its settings as it starts and writes them out as it ends, so the running one is ended first
        and the next conversion starts a fresh one. ⚠ **It is done once for the decks of one request, before the
        first of them is converted**: learned deck by deck, a new name in the second deck would end the soffice
        that drew the first, and the decks of one request would be drawn by two processes, which stand in for a
        missing typeface differently. Decks with no new name leave the running soffice as it is.
        """
        if new_font_rows(profile, list(decks)):
            self._stop_session()
            write_font_substitutions(profile, font_rows(profile, list(decks)))

    def _session_on(self, profile: Path) -> _Session:
        """The running soffice, or a new one when none runs."""
        if self._session is not None and not self._session.is_running():
            self._stop_session()  # it ended by itself (= idle, or done with its conversions)
        if self._session is None:
            self._session = _Session.start(profile, self.idle_seconds, self.conversions_per_start)
            if not self._is_stopped_at_exit:
                atexit.register(self._stop_at_exit)
                self._is_stopped_at_exit = True
        return self._session

    def _stop_session(self) -> None:
        session, self._session = self._session, None
        if session is not None:
            session.stop()


class _Session:
    """One running soffice: its process, the lock on its profile, and the socket it listens on."""

    def __init__(self, process: subprocess.Popen, lock: int, socket_path: Path, log_path: Path) -> None:
        self.process = process
        self.lock = lock
        self.socket_path = socket_path
        self.log_path = log_path
        self.conversions = 0

    @classmethod
    def start(cls, profile: Path, idle_seconds: float, conversions: int) -> _Session:
        """Start soffice on `profile` and return once it listens. Raises `_Unavailable` when it cannot."""
        executable = soffice_bin()
        socket_path = profile.parent / f"r-{os.getpid()}"
        if len(os.fsencode(socket_path)) > SOCKET_PATH_LIMIT:
            raise _Unavailable(f"the path {socket_path} is too long for a socket")
        log_path = socket_path.with_suffix(".log")
        lock = _claim_for_life(profile)
        process = None
        try:
            try:
                _install_script(profile)
            except OSError as reason:
                raise _Unavailable(f"the script could not be put in the profile: {reason}") from None
            _sweep(profile.parent)
            socket_path.unlink(missing_ok=True)
            environment = dict(soffice_environment(profile) or os.environ)
            environment |= {SOCKET_VARIABLE: str(socket_path), OWNER_VARIABLE: str(os.getpid()),
                            IDLE_VARIABLE: str(idle_seconds), CONVERSIONS_VARIABLE: str(conversions)}
            command = [*_HOLDER, executable, "--headless", "--norestore", "--nologo", "--nodefault",
                       f"-env:UserInstallation=file://{profile}", SCRIPT_URL]
            with _RUNNING.lock, open(log_path, "wb") as log:
                if _RUNNING.is_stopping:
                    raise RenderError("the preview is starting again; the deck is drawn once it has started")
                process = subprocess.Popen(command, stdout=log, stderr=log, env=environment, start_new_session=True,
                                           pass_fds=(lock,))
                _RUNNING.processes[process.pid] = process
            session = cls(process, lock, socket_path, log_path)
            session._wait_until_listening()
            session.hold_until(time.time() + idle_seconds)
            return session
        except BaseException:
            if process is not None:
                _stop_groups([(process.pid, process)])
                with _RUNNING.lock:
                    _RUNNING.processes.pop(process.pid, None)
            os.close(lock)
            socket_path.unlink(missing_ok=True)
            log_path.unlink(missing_ok=True)
            raise

    def is_running(self) -> bool:
        return self.process.poll() is None

    def ask(self, deck: Path, pdf: Path, deadline: float) -> str:
        """The answer soffice gives to a request for `pdf` from `deck`: `ok` or `error <why>`."""
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(deadline)
            self._connect(connection)
            connection.sendall(json.dumps({"source": str(deck), "target": str(pdf)}).encode() + b"\n")
            answer = b""
            while not answer.endswith(b"\n"):
                piece = connection.recv(4096)
                if not piece:
                    raise ConnectionError("soffice closed the connection before it answered")
                answer += piece
        return answer.decode("utf-8", "replace").strip()

    def hold_until(self, moment: float) -> None:
        """Write into the profile's lock when the soffice that holds it may be taken for stuck by another process."""
        os.ftruncate(self.lock, 0)
        os.pwrite(self.lock, f"{self.process.pid} {moment:.0f}\n".encode(), 0)

    def stop(self) -> None:
        """End soffice with everything it started, let the profile go, and remove its socket and log."""
        _stop_groups([(self.process.pid, self.process)])
        with _RUNNING.lock:
            _RUNNING.processes.pop(self.process.pid, None)
        os.close(self.lock)
        self.socket_path.unlink(missing_ok=True)
        self.log_path.unlink(missing_ok=True)

    def _connect(self, connection: socket.socket) -> None:
        for _ in range(CONNECT_TRIES):
            try:
                connection.connect(str(self.socket_path))
                return
            except (ConnectionRefusedError, FileNotFoundError):  # the socket is being made, or is gone
                if not self.is_running():
                    break
                time.sleep(POLL_SECONDS)
        raise ConnectionError("soffice does not listen")

    def _wait_until_listening(self) -> None:
        end = time.monotonic() + START_SECONDS
        while not self.socket_path.exists():
            if not self.is_running():
                raise _Unavailable("soffice ended before it listened: " + self._words())
            if time.monotonic() > end:
                raise _Unavailable(f"soffice did not listen within {START_SECONDS:.0f} s")
            time.sleep(POLL_SECONDS)

    def _words(self) -> str:
        """The end of what soffice said, on one line."""
        try:
            said = self.log_path.read_bytes()[-LOG_TAIL_BYTES:].decode("utf-8", "replace")
        except OSError:
            return "(nothing said)"
        return " ".join(said.split()) or "(nothing said)"


def _claim_for_life(profile: Path) -> int:
    """The profile's lock, held, when no other process runs soffice on it. Raises `_Busy` when one does.

    The lock file is the one a spawned soffice takes (= `render.convert_to_pdfs`), with the same holder record: the
    holder's process group and the time past which it is taken for stuck. A holder whose starter has ended, or
    that is past its time, is stopped; a live one is not waited for, since it holds the profile until it is idle.
    """
    profile.parent.mkdir(parents=True, exist_ok=True)
    lock = os.open(profile.with_name(f"{profile.name}.lock"), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        for _ in range(2):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                os.ftruncate(lock, 0)
                return lock
            except BlockingIOError:
                holder = os.pread(lock, 64, 0).split()
                if len(holder) == 2 and (time.time() > int(holder[1]) or _orphaned(int(holder[0]))):
                    _stop_groups([(int(holder[0]), None)])
        raise _Busy("another process runs soffice on the resident profile")
    except BaseException:
        os.close(lock)
        raise


def _install_script(profile: Path) -> None:
    """Put the script where soffice finds a script of the user (= in the profile), when it is not there as it is."""
    folder = profile / "user" / "Scripts" / "python"
    folder.mkdir(parents=True, exist_ok=True)
    installed = folder / SCRIPT_FILE.name
    text = SCRIPT_FILE.read_bytes()
    if not installed.is_file() or installed.read_bytes() != text:
        installed.write_bytes(text)


def _sweep(folder: Path) -> None:
    """Remove the sockets and logs that a preview which was killed left in `folder` (= the ones of a process that ended)."""
    for left in folder.glob("r-*"):
        pid = left.stem.removeprefix("r-")
        if not pid.isdigit() or int(pid) == os.getpid():
            continue
        try:
            os.kill(int(pid), 0)
        except ProcessLookupError:
            left.unlink(missing_ok=True)
        except PermissionError:  # a process of another user runs under that number
            pass
