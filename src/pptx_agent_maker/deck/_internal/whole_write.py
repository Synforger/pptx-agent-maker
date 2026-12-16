"""Writing a deck whole or not at all: the stages write a work file, and one `os.replace` puts it in place.

`deck.build.build` is the only caller. 出力の path は、build の間ずっと「前の完全な pptx」か「新しい完全な pptx」の
どちらかで、0 バイト・書きかけ・無い、の時間を持たない (= 常駐のプレビューは読めない pptx を一覧から外す)。
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

#: 作業の file の名前の後ろ。**`.pptx` で終わらせない** ― 一覧と案件の folder の glob が拾わないため
WORK_SUFFIX = ".building"


def work_path(destination: Path) -> Path:
    """The file the stages write while `destination` stays as it was (= beside it, so the swap is one rename)."""
    return destination.with_name(destination.name + WORK_SUFFIX)


@contextmanager
def whole_write(destination: Path) -> Iterator[Path]:
    """Hand over the work file to write; when the block ends well, swap it in for `destination` (the only swap).

    The block ending any other way removes the work file and leaves `destination` byte for byte as it was.
    """
    work = work_path(destination)
    try:
        yield work
        if destination.exists():
            shutil.copymode(destination, work)
        os.replace(work, destination)
    finally:
        work.unlink(missing_ok=True)
