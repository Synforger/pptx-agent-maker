"""Compare two built decks page by page: draw both and lay the pictures over each other, and read what each page holds.

`pptx-agent-maker compare` calls this and prints what `report.py` makes of it.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from .._common.slide import first_slide_number
from ..review import pair_pages
from .bake import bake_decks, open_pages
from .contents import content_changes
from .page_difference import PageDifference
from .pictures import compare_pictures


def compare_decks(before: Path, after: Path) -> list[PageDifference]:
    """One `PageDifference` per page position of the two decks.

    ⚠ **2 つの資料は 1 回の変換にまとめて渡す** (= 理由は `bake.bake_decks`)。書体がこの機械に無い時、代わりの
    書体は前後で揃うが、次の回には変わりうる。違う画素の数を、別の回の数と比べない。
    """
    for deck in (before, after):
        if not deck.is_file():
            raise FileNotFoundError(f"deck not found: {deck}")
    with tempfile.TemporaryDirectory(prefix="pptx-compare-") as scratch:
        pages_before, pages_after = bake_decks([before, after], Path(scratch))
        return compare_pictures(open_pages(pages_before), open_pages(pages_after))


def compare_contents(before: Path, after: Path) -> list[str]:
    """What the after deck gained, lost or moved, a line each (= empty when nothing).

    ⚠ **2 つは組み直した版どうしとして頁を組にする** (= `ids_kept=False`)。組み直した資料の頁の id は並び順なので、
    id で組むと、頁を 1 枚足し引きした後ろが全部別の頁と比べられる。
    """
    return content_changes(pair_pages(before, after, ids_kept=False),
                           first_slide_number(before), first_slide_number(after))
