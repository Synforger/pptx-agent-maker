"""One conversion per deck, a deadline on each, no profile shared with a conversion left running, and none left.

Starting the preview again (= `exec` when the toolkit changed) stops its conversions first, and a start removes the
work folders that earlier starts left.

LibreOffice is not started: the deck's conversion is swapped for a fake that waits, and soffice for a small
shell script that sleeps, so the tests see what the preview starts and stops without converting anything.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

from pptx_live_preview import render
from pptx_live_preview import state as st
from pptx_live_preview.render import Rasterized, RenderError

#: How long a test waits for a thread or a process before it calls the wait a failure.
WAIT_SECONDS = 10.0
#: How long a request made while the deck converts is given to come back before the conversion is let go.
ASKED_WAIT_SECONDS = 2.0
#: The deadline the fake soffice is given: far below the time it sleeps, and long enough for it to have started
#: its child on a busy machine.
SHORT_DEADLINE_SECONDS = 3.0
#: How long the fake soffice sleeps when nothing stops it.
FAKE_SLEEP_SECONDS = 30


class BlockingConversion:
    """Stands in for `to_pdf` and `rasterize`: the first conversion waits until released; counts what overlaps."""

    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()
        self.lock = threading.Lock()
        self.running = 0
        self.most_at_once = 0
        self.read: list[bytes] = []

    def to_pdf(self, pptx: Path, work_dir: Path, profile: Path) -> Path:
        with self.lock:
            self.running += 1
            self.most_at_once = max(self.most_at_once, self.running)
            self.read.append(pptx.read_bytes())
        self.started.set()
        self.release.wait(WAIT_SECONDS)
        with self.lock:
            self.running -= 1
        pdf = work_dir / "deck.pdf"
        pdf.write_bytes(b"pdf")
        return pdf

    def rasterize(self, pdf: Path, work_dir: Path, dpi: int) -> Rasterized:
        (work_dir / "full").mkdir(parents=True, exist_ok=True)
        (work_dir / "small").mkdir(parents=True, exist_ok=True)
        page, thumb = work_dir / "full" / "page-1.jpg", work_dir / "small" / "thumb-1.jpg"
        page.write_bytes(self.read[-1])
        thumb.write_bytes(self.read[-1])
        return Rasterized(pages=[page], thumbs=[thumb])


def _settled_save(deck: st.DeckState, content: bytes, mtime: float) -> None:
    """Write the deck and let the watch see it twice at one time, the way a finished save is seen."""
    deck.pptx.write_bytes(content)
    os.utime(deck.pptx, (mtime, mtime))
    deck.rerender_if_stale()
    deck.rerender_if_stale()


def test_three_requests_at_once_make_one_conversion_and_one_more_with_the_newest_deck(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A refresh, a page opened and a settled save, all while the deck converts: one runs, one more follows."""
    fake = BlockingConversion()
    monkeypatch.setattr(st, "to_pdf", fake.to_pdf)
    monkeypatch.setattr(st, "rasterize", fake.rasterize)
    pptx = tmp_path / "deck.pptx"
    pptx.write_bytes(b"first")
    deck = st.DeckState(pptx, cache_dir=tmp_path / "cache")

    first = threading.Thread(target=deck.rerender_if_stale, kwargs={"force": True})
    first.start()
    assert fake.started.wait(WAIT_SECONDS)
    asked = [threading.Thread(target=deck.rerender_if_stale, kwargs={"force": True, "rebuild": True}),
             threading.Thread(target=deck.rerender_if_stale, kwargs={"force": True}),
             threading.Thread(target=_settled_save, args=(deck, b"newest", 2000.0))]
    for thread in asked:
        thread.start()
    for thread in asked:  # each request returns at once, or is caught in a conversion of its own
        thread.join(ASKED_WAIT_SECONDS)
    fake.release.set()
    for thread in (first, *asked):
        thread.join(WAIT_SECONDS)
        assert not thread.is_alive()

    assert fake.most_at_once == 1
    assert len(fake.read) == 2
    assert fake.read[-1] == b"newest"
    assert deck.cache.current is not None and deck.slides == 1


def _fake_soffice(folder: Path, *, ignores_term: bool) -> tuple[Path, Path]:
    """A stand-in for soffice that writes its pid and its child's, then sleeps; and the file of those pids."""
    pids = folder / "pids.txt"
    script = folder / "soffice"
    trap = "trap '' TERM\n" if ignores_term else ""
    script.write_text(f"#!/bin/sh\n{trap}echo $$ >> '{pids}'\nsleep {FAKE_SLEEP_SECONDS} &\n"
                      f"echo $! >> '{pids}'\nwait\n")
    script.chmod(0o755)
    return script, pids


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    # A process that has ended but is not yet collected by its parent still answers; it no longer runs.
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")


def _all_gone(pids: Path) -> bool:
    end = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < end:
        if pids.exists() and not any(_alive(int(line)) for line in pids.read_text().split()):
            return True
        time.sleep(0.1)
    return False


def _all_gone_now(pids: Path) -> bool:
    return pids.exists() and not any(_alive(int(line)) for line in pids.read_text().split())


def _record_then_fail(seen: list[bool], pids: Path) -> str:
    """Note whether the left conversion had ended when this one started, and start nothing that converts."""
    seen.append(_all_gone_now(pids))
    return "/usr/bin/false"


def test_a_conversion_past_its_deadline_is_stopped_with_every_process_it_started(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """soffice that ignores SIGTERM, and the child it started, are both gone once the deadline passes."""
    script, pids = _fake_soffice(tmp_path, ignores_term=True)
    monkeypatch.setattr(render, "soffice_bin", lambda: str(script))
    monkeypatch.setattr(render, "conversion_deadline", lambda decks: SHORT_DEADLINE_SECONDS, raising=False)
    monkeypatch.setattr(render, "STOP_GRACE_SECONDS", 0.5, raising=False)
    deck = tmp_path / "deck.pptx"
    deck.write_bytes(b"deck")

    start = time.monotonic()
    with pytest.raises(RenderError, match="did not finish"):
        render.convert_to_pdfs([deck], tmp_path / "out", tmp_path / "profile-0")
    assert time.monotonic() - start < FAKE_SLEEP_SECONDS / 2
    assert len(pids.read_text().split()) == 2
    assert _all_gone(pids)


#: A process of its own that starts a conversion and ends without waiting for it, the way a preview that starts
#: itself again with `exec` leaves the conversion it had running. It ends once the fake soffice has started its
#: child, and the conversion has written its deadline beside the profile (= the lock file holds anything; a
#: preview without the lock writes none, so that wait is cut short).
LEAVER = textwrap.dedent("""
    import os, sys, threading, time
    from pathlib import Path
    from pptx_live_preview import render
    script, pids, profile, deadline = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), float(sys.argv[4])
    render.soffice_bin = lambda: script
    render.conversion_deadline = lambda decks: deadline
    deck = profile.parent / "left.pptx"
    deck.write_bytes(b"deck")
    converting = threading.Thread(target=render.convert_to_pdfs, args=([deck], profile.parent / "left", profile),
                                  daemon=True)
    converting.start()
    while not (pids.exists() and len(pids.read_text().split()) == 2) and converting.is_alive():
        time.sleep(0.05)
    lock, end = profile.with_name(profile.name + ".lock"), time.monotonic() + 2.0
    while not (lock.exists() and lock.stat().st_size) and time.monotonic() < end:
        time.sleep(0.05)
    if sys.argv[5:] == ["stay"]:  # the starter lives on, as another process converting on the same cache would
        print("started", flush=True)
        time.sleep(3600)
    os._exit(0)
""")


def _move_the_deadline_back(profile: Path) -> None:
    """Make the conversion left on `profile` one past its deadline, as if it had run that long."""
    lock = profile.with_name(profile.name + ".lock")
    holder = lock.read_text().split() if lock.exists() else []
    if holder:  # a preview without the lock writes none, and its left conversion is not told apart
        lock.write_text(f"{holder[0]} {time.time() - 1:.0f}\n")


def _leave_a_conversion(script: Path, pids: Path, profile: Path, deadline: float) -> None:
    subprocess.run([sys.executable, "-c", LEAVER, str(script), str(pids), str(profile), str(deadline)],
                   check=True, timeout=WAIT_SECONDS)


def test_a_profile_another_running_process_converts_on_is_not_lent_until_that_conversion_has_ended(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A conversion another live process runs on the profile is waited out, before converting on it."""
    script, pids = _fake_soffice(tmp_path, ignores_term=False)
    profile = tmp_path / "profiles" / "profile-0"
    profile.parent.mkdir()
    starter = subprocess.Popen([sys.executable, "-c", LEAVER, str(script), str(pids), str(profile),
                                str(FAKE_SLEEP_SECONDS * 2), "stay"], stdout=subprocess.PIPE, text=True)
    try:
        assert starter.stdout.readline().strip() == "started"
        assert not _all_gone_now(pids)

        seen: list[bool] = []
        monkeypatch.setattr(render, "soffice_bin", lambda: _record_then_fail(seen, pids))
        monkeypatch.setattr(render, "CLAIM_POLL_SECONDS", 0.1, raising=False)
        stopper = threading.Timer(1.5, lambda: [os.kill(int(pid), signal.SIGTERM)
                                                for pid in pids.read_text().split() if _alive(int(pid))])
        stopper.start()
        pool = render.ProfilePool(lambda: profile.parent, 1)
        with pool.lease() as lent, pytest.raises(RenderError):
            render.convert_to_pdfs([tmp_path / "deck.pptx"], tmp_path / "out", lent)
        stopper.join()
        assert seen == [True]
    finally:
        starter.kill()
        starter.wait()


def test_a_conversion_whose_starter_has_ended_is_stopped_at_once_by_the_next_one_on_its_profile(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A conversion left by a process that has ended is stopped with its child well before its deadline."""
    script, pids = _fake_soffice(tmp_path, ignores_term=True)
    profile = tmp_path / "profiles" / "profile-0"
    profile.parent.mkdir()
    _leave_a_conversion(script, pids, profile, deadline=FAKE_SLEEP_SECONDS * 2)
    assert not _all_gone_now(pids)

    seen: list[bool] = []
    monkeypatch.setattr(render, "soffice_bin", lambda: _record_then_fail(seen, pids))
    monkeypatch.setattr(render, "CLAIM_POLL_SECONDS", 0.1, raising=False)
    monkeypatch.setattr(render, "STOP_GRACE_SECONDS", 0.5, raising=False)
    start = time.monotonic()
    with pytest.raises(RenderError):
        render.convert_to_pdfs([tmp_path / "deck.pptx"], tmp_path / "out", profile)
    assert time.monotonic() - start < FAKE_SLEEP_SECONDS / 2
    assert seen == [True]


def test_a_conversion_left_running_past_its_deadline_is_stopped_by_the_next_one_on_its_profile(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The next conversion on the profile stops a left conversion whose deadline has passed, and its child."""
    script, pids = _fake_soffice(tmp_path, ignores_term=True)
    profile = tmp_path / "profiles" / "profile-0"
    profile.parent.mkdir()
    _leave_a_conversion(script, pids, profile, deadline=FAKE_SLEEP_SECONDS * 2)
    assert not _all_gone_now(pids)
    _move_the_deadline_back(profile)

    seen: list[bool] = []
    monkeypatch.setattr(render, "soffice_bin", lambda: _record_then_fail(seen, pids))
    monkeypatch.setattr(render, "CLAIM_POLL_SECONDS", 0.1, raising=False)
    monkeypatch.setattr(render, "STOP_GRACE_SECONDS", 0.5, raising=False)
    start = time.monotonic()
    with pytest.raises(RenderError):
        render.convert_to_pdfs([tmp_path / "deck.pptx"], tmp_path / "out", profile)
    assert time.monotonic() - start < FAKE_SLEEP_SECONDS / 2
    assert seen == [True]



class _Stop(Exception):
    """Ends the toolkit's watching loop from inside a test, in place of starting again."""


def _gone_for_good(pid: int) -> bool:
    """The process has ended and is collected: not even a zombie is left of it."""
    return not subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()


def test_starting_again_stops_every_conversion_first_and_leaves_no_zombie(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """When the toolkit changed, the preview stops its conversions (and what they started) before `exec`."""
    from pptx_agent_maker import __main__ as entry

    script, pids = _fake_soffice(tmp_path, ignores_term=True)
    monkeypatch.setattr(render, "soffice_bin", lambda: str(script))
    monkeypatch.setattr(render, "STOP_GRACE_SECONDS", 0.5, raising=False)
    deck = tmp_path / "deck.pptx"
    deck.write_bytes(b"deck")
    failed: list[Exception] = []

    def convert() -> None:
        try:
            render.convert_to_pdfs([deck], tmp_path / "out", tmp_path / "profile-0")
        except RenderError as error:
            failed.append(error)

    converting = threading.Thread(target=convert, daemon=True)
    converting.start()
    end = time.monotonic() + WAIT_SECONDS
    while not (pids.exists() and len(pids.read_text().split()) == 2) and time.monotonic() < end:
        time.sleep(0.05)
    shell, child = (int(pid) for pid in pids.read_text().split())

    seen: list[tuple[bool, bool]] = []

    def starting_again(*_arguments: object) -> None:
        seen.append((_gone_for_good(shell), not _alive(child)))
        raise _Stop

    monkeypatch.setattr(entry, "RESTART_POLL_S", 0.0)
    monkeypatch.setattr(entry, "_fingerprint", lambda: "changed")
    monkeypatch.setattr(entry.os, "execv", starting_again)
    with pytest.raises(_Stop):
        entry._restart_when_changed("start")
    assert seen == [(True, True)]
    converting.join(WAIT_SECONDS)
    assert len(failed) == 1  # the stopped conversion fails as any stopped one does; the new start draws it again


def _work_folder(root: Path, pid: int, start: str) -> Path:
    folder = root / "_work" / f"work-{pid}-{start}-left"
    folder.mkdir(parents=True)
    (folder / "deck.pdf").write_bytes(b"pdf")
    return folder


def test_a_start_removes_the_work_folders_earlier_starts_left_and_works_under_the_cache(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A dead process's folder and this process's from before `exec` go; a living process's stays."""
    fake = BlockingConversion()
    fake.release.set()
    used: list[Path] = []

    def to_pdf(pptx: Path, work_dir: Path, profile: Path) -> Path:
        used.append(work_dir)
        return fake.to_pdf(pptx, work_dir, profile)

    monkeypatch.setattr(st, "to_pdf", to_pdf)
    monkeypatch.setattr(st, "rasterize", fake.rasterize)
    root = st.private_cache_root()
    ended = subprocess.Popen(["/usr/bin/true"])
    ended.wait()
    left_by_the_dead = _work_folder(root, ended.pid, "0123abcd")
    left_before_exec = _work_folder(root, os.getpid(), "0123abcd")
    still_used = _work_folder(root, os.getppid(), "0123abcd")
    pptx = tmp_path / "deck.pptx"
    pptx.write_bytes(b"deck")

    assert st.DeckState(pptx, cache_dir=tmp_path / "cache").rerender_if_stale(force=True)
    assert not left_by_the_dead.exists() and not left_before_exec.exists()
    assert still_used.exists()
    assert len(used) == 1 and used[0].parent == root / "_work"
    assert not used[0].exists()
