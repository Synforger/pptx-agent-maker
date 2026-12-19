"""`pages`: draw a built deck as a PDF and one picture per page, the pictures named by the numbers PowerPoint prints.

`__main__` が呼ぶ (= 読み書き)。変換はプレビューと `compare` が通る道 (= `compare/bake.py`: 番号を PowerPoint と同じに
揃えた写しを作ってから、プレビューの取り替えの口 `Converter` に渡す) の 1 本で、ここから `soffice` を直に呼ばない。
常駐の soffice が使えれば Dock に出ない常駐で描き、使えなければ 1 本ずつの soffice に落ちる (= 終わるまで Dock に出る)。
呼ぶ前に、プレビューの部品が import できる所に在ること (= checkout のプレビューは `__main__` が道に載せる)。
"""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from ..._common.slide import first_slide_number, read
from ...compare.bake import bake_decks_with_pdfs
from ..files.page_pictures import pdf_name, picture_names, pictures_folder
from ..files.workspace import Workspace


class PagesError(RuntimeError):
    """The deck cannot be drawn as pages: it is not built, or what was drawn does not match its pages."""


@dataclass(frozen=True)
class DrawnPages:
    """What `draw_pages` wrote."""

    pdf: Path
    folder: Path
    names: list[str]
    first_number: int


def draw_pages(workspace: Workspace, deck: Path) -> DrawnPages:
    """Draw a built deck into the project's `pages` folder, replacing the pictures and the PDF drawn before.

    ⚠ **前の絵を先に消す。**頁が減った資料で古い頁の絵が残ると、番号と頁が合わなくなる。消すのは、この資料の
    folder の中の、前に書いた絵 (`p*.png`) と PDF だけ。
    """
    if not deck.is_file():
        raise PagesError(f"no deck at {deck}: build it first (task build -- <manifest>)")
    first_number = first_slide_number(deck)
    with tempfile.TemporaryDirectory(prefix="pages-") as work:
        ((pdf, pictures),) = bake_decks_with_pdfs([deck], Path(work))
        pages = len(read(deck))
        if len(pictures) != pages:
            raise PagesError(f"{deck.name} has {pages} pages but LibreOffice drew {len(pictures)}: "
                             "the numbers on the pictures would not be the pages' numbers")
        folder = pictures_folder(workspace.pages, deck)
        _clear(folder)
        names = picture_names(first_number, pages)
        for picture, name in zip(pictures, names):
            shutil.copyfile(picture, folder / name)
        shutil.copyfile(pdf, folder / pdf_name(deck))
    return DrawnPages(pdf=folder / pdf_name(deck), folder=folder, names=names, first_number=first_number)


def _clear(folder: Path) -> None:
    """Make `folder` ready to be written: it exists, and holds none of the pictures and PDFs an earlier run wrote."""
    folder.mkdir(parents=True, exist_ok=True)
    for old in [*folder.glob("p*.png"), *folder.glob("*.pdf")]:
        old.unlink()
