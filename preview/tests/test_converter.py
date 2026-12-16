"""A resident soffice: asked for each conversion, ended with the preview, and left for a soffice of its own where it is not to be had.

LibreOffice is not started. `soffice` is swapped for a small python script that runs the real
`soffice_server.py` with `uno` replaced, so these tests see what `Resident` starts, asks and stops, and what the
script does with the socket, the clock and its owner, without converting anything.
"""

from __future__ import annotations

import fcntl
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from pptx_live_preview.converter import Resident, Spawned, chosen
from pptx_live_preview.converter import _resident
from pptx_live_preview.converter.choice import CONVERTER_VARIABLE
from pptx_live_preview.render import RenderError, conversions_stopped

#: How long a test waits for a process to end before it calls the wait a failure.
WAIT_SECONDS = 8.0
#: The deadline a conversion is given where a test makes one pass: far under the time the fake takes.
SHORT_DEADLINE_SECONDS = 1.0
#: A fake conversion that is slow sleeps this long, far past any deadline a test sets.
SLOW_SECONDS = 30

FAKE_SOFFICE = '''
import os, sys, types, importlib.util, time

class _Document:
    def __init__(self, source): self.source = source
    def storeToURL(self, url, properties):
        if os.path.basename(self.source).startswith("slow"):
            time.sleep(%(slow)d)
        open(url.removeprefix("file://"), "wb").write(b"%%PDF fake of " + self.source.encode())
    def close(self, _): pass

class _Desktop:
    def loadComponentFromURL(self, url, target, flags, properties):
        source = url.removeprefix("file://")
        if os.path.basename(source).startswith("broken"):
            raise RuntimeError("this deck is broken")
        return _Document(source)

class _Property:
    pass

uno = types.ModuleType("uno"); uno.systemPathToFileUrl = lambda path: "file://" + path
beans = types.ModuleType("com.sun.star.beans"); beans.PropertyValue = _Property
for name, module in (("uno", uno), ("com", types.ModuleType("com")), ("com.sun", types.ModuleType("com.sun")),
                     ("com.sun.star", types.ModuleType("com.sun.star")), ("com.sun.star.beans", beans)):
    sys.modules[name] = module

with open(os.environ["FAKE_STARTS"], "a") as starts:
    starts.write("start\\n")
spec = importlib.util.spec_from_file_location("soffice_server", os.environ["FAKE_SCRIPT"])
server = importlib.util.module_from_spec(spec)
server.XSCRIPTCONTEXT = types.SimpleNamespace(getDesktop=_Desktop)
spec.loader.exec_module(server)
server.serve()
''' % {"slow": SLOW_SECONDS}


class RecordingFallback:
    """Stands in for `Spawned`: writes a PDF for each deck and counts what it was asked."""

    def __init__(self) -> None:
        self.calls = 0

    def convert(self, decks, work_dir: Path, profile: Path) -> list[Path]:
        self.calls += 1
        pdfs = []
        for deck in decks:
            pdf = work_dir / f"{deck.stem}.pdf"
            pdf.write_bytes(b"%PDF fallback")
            pdfs.append(pdf)
        return pdfs


@pytest.fixture
def fake_soffice(short_folder: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """`soffice` as a small python script that serves with the real `soffice_server.py`; the file it counts its starts in."""
    program = short_folder / "fake_soffice.py"
    program.write_text(FAKE_SOFFICE, encoding="utf-8")
    launcher = short_folder / "soffice"
    launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{program}" "$@"\n', encoding="utf-8")
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR)
    starts = short_folder / "starts"
    starts.write_text("", encoding="utf-8")
    monkeypatch.setattr(_resident, "soffice_bin", lambda: str(launcher))
    monkeypatch.setenv("FAKE_SCRIPT", str(_resident.SCRIPT_FILE))
    monkeypatch.setenv("FAKE_STARTS", str(starts))
    return starts


def _starts(starts: Path) -> int:
    return len(starts.read_text(encoding="utf-8").split())


def _deck(folder: Path, name: str = "deck") -> Path:
    deck = folder / f"{name}.pptx"
    deck.write_bytes(b"not a real deck: nothing reads it")
    return deck


def _is_gone(group: int) -> bool:
    try:
        os.killpg(group, 0)
    except (ProcessLookupError, PermissionError):  # macOS answers EPERM for a group that ended and is not yet collected
        return True
    return False


def _wait_until_gone(group: int) -> bool:
    end = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < end:
        if _is_gone(group):
            return True
        time.sleep(0.05)
    return False


def _wait_until_ended(resident: Resident, group: int) -> bool:
    """Whether a soffice that ends by itself is gone, its leader collected first (= `process_id` polls it).

    Linux keeps an ended leader in its group until its parent collects it; macOS answers EPERM for it instead.
    """
    end = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < end:
        if resident.process_id is None and _is_gone(group):
            return True
        time.sleep(0.05)
    return False


@pytest.fixture
def resident(short_folder: Path, fake_soffice: Path):
    """A `Resident` with a recording fallback, stopped when the test ends."""
    made = Resident(RecordingFallback())
    yield made
    made.stop()


def _convert(resident: Resident, folder: Path, name: str = "deck") -> Path:
    return resident.convert([_deck(folder, name)], folder, folder / "profile-0")[0]


def test_the_environment_names_the_converter_and_resident_is_the_default(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    assert isinstance(chosen({}), Resident)
    assert isinstance(chosen({CONVERTER_VARIABLE: "auto"}), Resident)
    assert isinstance(chosen({CONVERTER_VARIABLE: " Spawned "}), Spawned)
    assert isinstance(chosen({CONVERTER_VARIABLE: "resdient"}), Resident), "a word it does not know is the default"
    assert "resdient" in capsys.readouterr().err, "and is told"
    assert isinstance(chosen({}).fallback, Spawned)


def test_one_soffice_answers_every_conversion_and_the_pdf_is_named_after_the_deck(
        resident: Resident, short_folder: Path, fake_soffice: Path) -> None:
    first = _convert(resident, short_folder, "first")
    group = resident.process_id
    second = _convert(resident, short_folder, "second")
    assert (first.name, second.name) == ("first.pdf", "second.pdf")
    assert first.read_bytes().startswith(b"%PDF fake of "), "the soffice answered, not the fallback"
    assert resident.process_id == group and _starts(fake_soffice) == 1
    assert resident.fallback.calls == 0


def test_a_deck_soffice_cannot_open_is_told_and_the_soffice_stays_for_the_next(
        resident: Resident, short_folder: Path, fake_soffice: Path) -> None:
    _convert(resident, short_folder)
    group = resident.process_id
    with pytest.raises(RenderError, match="this deck is broken"):
        _convert(resident, short_folder, "broken")
    _convert(resident, short_folder)
    assert resident.process_id == group and _starts(fake_soffice) == 1


def test_stopping_ends_the_soffice_and_the_next_conversion_starts_another(
        resident: Resident, short_folder: Path, fake_soffice: Path) -> None:
    _convert(resident, short_folder)
    group = resident.process_id
    resident.stop()
    assert _wait_until_gone(group) and resident.process_id is None
    _convert(resident, short_folder)
    assert resident.process_id not in (None, group) and _starts(fake_soffice) == 2


def test_a_soffice_idle_past_its_time_ends_by_itself_and_the_next_conversion_starts_another(
        short_folder: Path, fake_soffice: Path) -> None:
    resident = Resident(RecordingFallback(), idle_seconds=1.0)
    try:
        _convert(resident, short_folder)
        group = resident.process_id
        assert _wait_until_ended(resident, group), "it ended without being stopped"
        _convert(resident, short_folder)
        assert resident.process_id not in (None, group) and _starts(fake_soffice) == 2
    finally:
        resident.stop()


def test_a_soffice_that_has_done_the_conversions_it_was_given_is_replaced(
        short_folder: Path, fake_soffice: Path) -> None:
    resident = Resident(RecordingFallback(), conversions_per_start=2)
    try:
        for _ in range(5):
            assert _convert(resident, short_folder).read_bytes().startswith(b"%PDF fake of ")
        assert _starts(fake_soffice) == 3, "two, two and one"
    finally:
        resident.stop()


def test_a_conversion_past_its_deadline_stops_the_soffice_with_all_it_started_and_the_next_starts_another(
        resident: Resident, short_folder: Path, fake_soffice: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _convert(resident, short_folder)
    group = resident.process_id
    monkeypatch.setattr(_resident, "conversion_deadline", lambda decks: SHORT_DEADLINE_SECONDS)
    with pytest.raises(RenderError, match="did not finish"):
        _convert(resident, short_folder, "slow")
    assert _is_gone(group) and resident.process_id is None
    _convert(resident, short_folder)
    assert resident.process_id not in (None, group)


def test_the_preview_starting_again_stops_the_soffice_and_starts_none_until_it_is_over(
        resident: Resident, short_folder: Path, fake_soffice: Path) -> None:
    _convert(resident, short_folder)
    group = resident.process_id
    with conversions_stopped():
        assert _wait_until_gone(group)
        with pytest.raises(RenderError, match="starting again"):
            _convert(resident, short_folder)
    _convert(resident, short_folder)
    assert resident.process_id not in (None, group)
    assert resident.fallback.calls == 0, "a preview starting again is not a soffice that is not to be had"


def test_a_soffice_that_cannot_listen_sends_this_and_every_later_conversion_to_the_fallback(
        short_folder: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    starts = short_folder / "starts"
    launcher = short_folder / "soffice"
    launcher.write_text(f'#!/bin/sh\necho started >> "{starts}"\necho "no script provider" >&2\nexit 3\n', encoding="utf-8")
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setattr(_resident, "soffice_bin", lambda: str(launcher))
    fallback = RecordingFallback()
    resident = Resident(fallback)
    try:
        assert _convert(resident, short_folder).read_bytes() == b"%PDF fallback"
        said = capsys.readouterr().err
        assert "not available" in said and "no script provider" in said, "one line says why"
        _convert(resident, short_folder)
        assert fallback.calls == 2 and len(starts.read_text(encoding="utf-8").split()) == 1, "it is not tried again"
    finally:
        resident.stop()


def test_a_profile_another_live_process_runs_soffice_on_is_not_waited_for(
        short_folder: Path, fake_soffice: Path) -> None:
    held = short_folder / f"{_resident.PROFILE_NAME}.lock"
    with open(held, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        lock.write(f"{os.getpid()} {time.time() + 600:.0f}\n")
        lock.flush()
        fallback = RecordingFallback()
        resident = Resident(fallback)
        try:
            started = time.monotonic()
            _convert(resident, short_folder)
            assert fallback.calls == 1 and time.monotonic() - started < WAIT_SECONDS
            assert _starts(fake_soffice) == 0
        finally:
            resident.stop()


def test_a_profile_another_process_held_is_asked_for_again_once_it_lets_go_and_the_line_is_written_twice_only(
        short_folder: Path, fake_soffice: Path, capsys) -> None:
    held = short_folder / f"{_resident.PROFILE_NAME}.lock"
    fallback = RecordingFallback()
    resident = Resident(fallback)
    try:
        with open(held, "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            lock.write(f"{os.getpid()} {time.time() + 600:.0f}\n")
            lock.flush()
            assert _convert(resident, short_folder, "first").read_bytes() == b"%PDF fallback"
            assert _convert(resident, short_folder, "second").read_bytes() == b"%PDF fallback"
            assert _starts(fake_soffice) == 0
        assert _convert(resident, short_folder, "third").read_bytes().startswith(b"%PDF fake of "), "it is the resident again"
        _convert(resident, short_folder, "fourth")
        assert fallback.calls == 2 and _starts(fake_soffice) == 1
        said = capsys.readouterr().err.splitlines()
        assert [line for line in said if "not available" in line] == [], "a held profile is not a soffice that cannot be had"
        assert len([line for line in said if "busy" in line]) == 1, "one line for the whole time it was held"
        assert len([line for line in said if "back" in line]) == 1, "and one when it is had again"
    finally:
        resident.stop()


def test_a_soffice_whose_preview_has_gone_ends_by_itself_and_leaves_no_socket(
        short_folder: Path, fake_soffice: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    socket_path = short_folder / "s"
    environment = {**os.environ, _resident.SOCKET_VARIABLE: str(socket_path), _resident.OWNER_VARIABLE: str(gone.pid),
                   _resident.IDLE_VARIABLE: "600", _resident.CONVERSIONS_VARIABLE: "100"}
    program = short_folder / "fake_soffice.py"
    program.write_text(FAKE_SOFFICE, encoding="utf-8")
    started = time.monotonic()
    subprocess.run([sys.executable, str(program)], env=environment, timeout=WAIT_SECONDS, check=True)
    assert time.monotonic() - started < WAIT_SECONDS and not socket_path.exists()


def test_the_names_the_preview_and_the_script_read_their_settings_by_are_the_same() -> None:
    script = _resident.SCRIPT_FILE.read_text(encoding="utf-8")
    in_script = dict(re.findall(r'^(\w+_VARIABLE) = "(.*)"$', script, flags=re.MULTILINE))
    in_preview = {name: getattr(_resident, name) for name in in_script}
    assert set(in_script) == {"SOCKET_VARIABLE", "OWNER_VARIABLE", "IDLE_VARIABLE", "CONVERSIONS_VARIABLE"}
    assert in_preview == in_script


class _ApplicationServices:
    """Stands in for the ApplicationServices framework: records each `TransformProcessType` and answers `status`."""

    def __init__(self, status: int = 0) -> None:
        self.calls: list[tuple[int, int, int]] = []

        def transform_process_type(serial, transform: int) -> int:
            self.calls.append((serial._obj.highLongOfPSN, serial._obj.lowLongOfPSN, transform))
            return status

        # a function, not a method: the real one is given `argtypes` and `restype`, which a method cannot hold
        self.TransformProcessType = transform_process_type


def _serve_the_script(system_name: str, services, short_folder: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Run `serve` of the real script, with `uno` and the framework replaced, on `system_name`, with nothing to convert.

    The list it returns holds one word for each time the script asked for its desktop, which it does after the icon.
    """
    import ctypes
    import importlib.util
    import types

    beans = types.ModuleType("com.sun.star.beans")
    beans.PropertyValue = type("PropertyValue", (), {})
    for module_name, fake_module in (("uno", types.ModuleType("uno")), ("com", types.ModuleType("com")),
                         ("com.sun", types.ModuleType("com.sun")), ("com.sun.star", types.ModuleType("com.sun.star")),
                         ("com.sun.star.beans", beans)):
        monkeypatch.setitem(sys.modules, module_name, fake_module)
    monkeypatch.setattr(sys, "platform", system_name)
    if isinstance(services, Exception):
        def load(path: str):
            raise services
        monkeypatch.setattr(ctypes, "CDLL", load)
    else:
        monkeypatch.setattr(ctypes, "CDLL", lambda path: services)
    for variable, value in ((_resident.SOCKET_VARIABLE, str(short_folder / "s")), (_resident.OWNER_VARIABLE, str(os.getpid())),
                            (_resident.IDLE_VARIABLE, "600"), (_resident.CONVERSIONS_VARIABLE, "0")):
        monkeypatch.setenv(variable, value)
    spec = importlib.util.spec_from_file_location("soffice_server_dock", _resident.SCRIPT_FILE)
    server = importlib.util.module_from_spec(spec)
    reached: list[str] = []
    server.XSCRIPTCONTEXT = types.SimpleNamespace(getDesktop=lambda: reached.append("desktop"))
    spec.loader.exec_module(server)
    server.serve()
    return reached


def test_on_macos_the_soffice_turns_itself_into_a_process_with_no_icon_before_it_serves(
        short_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    services = _ApplicationServices()
    _serve_the_script("darwin", services, short_folder, monkeypatch)
    assert services.calls == [(0, 2, 4)], "this process (= kCurrentProcess) becomes a UIElement application, once"


def test_off_macos_the_soffice_is_left_as_it_is(short_folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    services = _ApplicationServices()
    _serve_the_script("linux", services, short_folder, monkeypatch)
    assert services.calls == []


@pytest.mark.parametrize("services", [_ApplicationServices(status=-50), OSError("no such framework")],
                         ids=["it answers a status", "it cannot be loaded"])
def test_where_the_icon_cannot_be_removed_one_line_says_so_and_the_soffice_serves(
        services, short_folder: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    reached = _serve_the_script("darwin", services, short_folder, monkeypatch)
    said = capsys.readouterr().err.splitlines()
    assert len(said) == 1 and "Dock" in said[0], said
    assert reached == ["desktop"], "and it went on to serve"


def test_nothing_is_written_outside_the_profiles_folder_and_what_is_written_there_goes_with_the_soffice(
        resident: Resident, short_folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    temporary = tmp_path / "temporary"
    temporary.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temporary))
    _convert(resident, short_folder)
    assert [path.name for path in short_folder.glob("r-*")], "the socket and the log stand beside the profile while it runs"
    resident.stop()
    assert list(temporary.iterdir()) == []
    assert list(short_folder.glob("r-*")) == [], "and are gone with the soffice"


def test_where_the_path_of_the_socket_is_too_long_the_conversion_goes_to_the_fallback(
        short_folder: Path, fake_soffice: Path, capsys) -> None:
    deep = short_folder / ("d" * _resident.SOCKET_PATH_LIMIT)
    deep.mkdir()
    fallback = RecordingFallback()
    resident = Resident(fallback)
    try:
        assert _convert(resident, deep).read_bytes() == b"%PDF fallback"
        assert "too long" in capsys.readouterr().err and _starts(fake_soffice) == 0
    finally:
        resident.stop()


def test_a_socket_and_a_log_a_killed_preview_left_are_removed_by_the_next_start(
        resident: Resident, short_folder: Path) -> None:
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    gone.wait()
    left = [short_folder / f"r-{gone.pid}", short_folder / f"r-{gone.pid}.log"]
    for path in left:
        path.write_bytes(b"")
    _convert(resident, short_folder)
    assert not any(path.exists() for path in left)


def test_where_the_script_cannot_be_put_in_the_profile_the_conversion_goes_to_the_fallback(
        short_folder: Path, fake_soffice: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setattr(_resident, "SCRIPT_FILE", short_folder / "gone.py")
    fallback = RecordingFallback()
    resident = Resident(fallback)
    try:
        assert _convert(resident, short_folder).read_bytes() == b"%PDF fallback"
        assert "script" in capsys.readouterr().err and _starts(fake_soffice) == 0
    finally:
        resident.stop()


def test_the_script_soffice_runs_stands_in_packages_so_that_an_installed_preview_has_it() -> None:
    """A folder with no `__init__.py` is left out of the wheel with what is in it, and the resident soffice has no script."""
    folder = _resident.SCRIPT_FILE.parent
    assert _resident.SCRIPT_FILE.is_file()
    assert (folder / "__init__.py").is_file() and (folder.parent / "__init__.py").is_file()
