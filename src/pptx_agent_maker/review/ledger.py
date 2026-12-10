"""Remembering what the toolkit last wrote, so a human edit is never overwritten.

⚠ **これが無いと、人が GUI で直した版を次のビルドが黙って消す。**実際に一度、
手で直した版を「余計な複製」と判断して消し、復元できなくした。

記録するのは中身の hash 1 つだけ (= 焼き直しても同じ宣言なら同じ hash)。
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import shutil
import tempfile
import unicodedata
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

#: ツールが案件の folder に置く唯一のもの。**案件の持ち物と同じ階層に散らさない** ―
#: 直下に並ぶのはマニフェストと焼いたデッキと素材だけ、という形を守る。
STATE = ".pptx-agent-maker"
LEDGER = "built.json"
#: The file beside the ledger that builds take in turn while they change it
LEDGER_LOCK = "built.lock"
LAST = "last"


def _state(deck: Path) -> Path:
    return Path(deck).parent / STATE


def _key(name: str) -> str:
    """A deck's file name as the ledger keys it: one Unicode form for the typed and the listed name.

    The build writes the name from the manifest and a later command reads the name a person typed
    or the shell completed; with voiced kana one can be composed (NFC) and the other decomposed.
    """
    return unicodedata.normalize("NFC", name)


def _read(ledger: Path) -> dict[str, str]:
    """The ledger's entries, keyed the way `_key` spells them (entries written before stay found)."""
    return {_key(name): digest for name, digest in json.loads(ledger.read_text()).items()}


def _digest(deck: Path) -> str:
    return hashlib.sha256(Path(deck).read_bytes()).hexdigest()


def _path(deck: Path) -> Path:
    return _state(deck) / LEDGER


def remember(deck: Path) -> None:
    """Record the deck as the toolkit's own output, and keep one copy of it.

    ⚠ **1 世代だけ。**旧世代はビルドのたびに控えを増やし、片付ける口が無いまま大きく膨らんで
    なった。ここが残すのは「最後に機械が焼いた 1 本」で、人の直しとの差分を取るためだけに在る。
    """
    deck = Path(deck)
    ledger = _path(deck)
    with held(ledger.with_name(LEDGER_LOCK)):
        # ⚠ **2 本の build が同時に記録を読んで書き戻すと、後の方が先の方の指紋を古い値で上書きする。**
        # 同じ workspace で本番と試しの build を同時に流した時、次の build が自分の資料を「手で直された」と
        # 読んで止まり、同じ中身の退避が十数本溜まった。読む → 足す → 書くを、隣の lock file の排他の中で行う。
        known = _read(ledger) if ledger.is_file() else {}
        known[_key(deck.name)] = _digest(deck)
        _write(ledger, json.dumps(known, indent=2, sort_keys=True))

    shelf = _state(deck) / LAST
    shelf.mkdir(parents=True, exist_ok=True)
    shutil.copy2(deck, shelf / deck.name)


@contextmanager
def held(lock_file: Path) -> Iterator[None]:
    """Let one holder at a time, across threads and processes, past `lock_file` (= made if it is not there)."""
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_file, "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # the lock goes when the file is closed, however the block ends
        yield


def _write(ledger: Path, text: str) -> None:
    """Write the ledger whole or not at all (= a reader never sees half of it)."""
    handle, written = tempfile.mkstemp(dir=ledger.parent, prefix=".built-", suffix=".json")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            file.write(text)
        os.replace(written, ledger)
    except BaseException:
        Path(written).unlink(missing_ok=True)
        raise


def last_machine_build(deck: Path) -> Path | None:
    """The copy of what the toolkit last wrote, if there is one."""
    candidate = _state(deck) / LAST / Path(deck).name
    return candidate if candidate.is_file() else None


def touched_by_hand(deck: Path) -> bool:
    """True when the file on disk is not what the toolkit last wrote."""
    deck = Path(deck)
    if not deck.is_file():
        return False
    ledger = _path(deck)
    if not ledger.is_file():
        return True  # something is there that we never wrote
    return _read(ledger).get(_key(deck.name)) != _digest(deck)
