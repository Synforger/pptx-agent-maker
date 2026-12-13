"""A page the resident soffice draws is the page a soffice of its own draws, pixel for pixel.

LibreOffice and poppler are started for real, so this runs only where they are. A typeface the machine does not
have is drawn in one the machine picks, and that pick is not the same from one soffice to the next, so the decks
here use typefaces every machine has, and a machine whose own soffice draws the same deck twice differently is
left out (= there is no picture to hold the resident one to).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

from pptx_live_preview.converter import Resident, Spawned
from pptx_live_preview.render import RenderError, pdftoppm_bin, soffice_bin

#: A typeface every machine the preview runs on has.
TYPEFACE = "Arial"
#: The resolution the pages are compared at: coarse enough to be quick, fine enough to show a letter's shape.
COMPARE_DPI = 48
#: What a test is given: a profile that has never run starts slowly, and this runs two converters on two of them.
LIMIT_SECONDS = 240


def _has_libreoffice() -> bool:
    try:
        soffice_bin(), pdftoppm_bin()
    except RenderError:
        return False
    return True


needs_libreoffice = pytest.mark.skipif(not _has_libreoffice(), reason="LibreOffice and poppler are needed")


def _deck(path: Path, pages: int) -> Path:
    """A deck of `pages` pages that each carry words, a coloured shape and a table, all in one typeface."""
    prs = Presentation()
    for position in range(pages):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        words = slide.shapes.add_textbox(Inches(0.5), Inches(0.4), Inches(9), Inches(1))
        run = words.text_frame.paragraphs[0].add_run()
        run.text = f"Page {position + 1}: a title that is a little long, to wrap or not"
        run.font.name, run.font.size = TYPEFACE, Pt(26)
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.5), Inches(1.6), Inches(3 + position % 4), Inches(1.5))
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor(0x1F + 12 * position % 200, 0x5F, 0xAA)
        table = slide.shapes.add_table(3, 3, Inches(0.5), Inches(3.6), Inches(6), Inches(1.5)).table
        for row in range(3):
            for column in range(3):
                cell = table.cell(row, column)
                cell.text = f"{position}.{row}.{column}"
                cell.text_frame.paragraphs[0].runs[0].font.name = TYPEFACE
    prs.save(path)
    return path


def _pictures(pdf: Path, folder: Path) -> list[bytes]:
    """The pages of `pdf` as PNG bytes, in order."""
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run([pdftoppm_bin(), "-r", str(COMPARE_DPI), "-png", str(pdf), str(folder / "page")], check=True)
    return [page.read_bytes() for page in sorted(folder.glob("page-*.png"))]


def _drawn(converter, deck: Path, folder: Path, profile: Path) -> list[bytes]:
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    shutil.copy(deck, folder / deck.name)
    return _pictures(converter.convert([folder / deck.name], folder, profile)[0], folder / "pictures")


@needs_libreoffice
@pytest.mark.timeout(LIMIT_SECONDS)
@pytest.mark.parametrize("pages", [3, 12])
def test_the_pages_a_resident_soffice_draws_are_the_pages_a_soffice_of_its_own_draws(
        tmp_path: Path, short_folder: Path, pages: int) -> None:
    deck = _deck(tmp_path / "deck.pptx", pages)
    spawned, resident = Spawned(), Resident(Spawned())
    try:
        by_spawned = _drawn(spawned, deck, tmp_path / "spawned-1", short_folder / "profile-0")
        if _drawn(spawned, deck, tmp_path / "spawned-2", short_folder / "profile-0") != by_spawned:
            pytest.skip("this machine's soffice does not draw one deck twice the same, so there is nothing to hold to")
        by_resident = _drawn(resident, deck, tmp_path / "resident-1", short_folder / "profile-1")
        assert resident.process_id is not None, "the soffice that drew was the resident one, not the fallback"
        again = _drawn(resident, deck, tmp_path / "resident-2", short_folder / "profile-1")
    finally:
        resident.stop()
    assert len(by_spawned) == pages
    assert by_resident == by_spawned, "the first conversion of a resident soffice"
    assert again == by_spawned, "a later conversion of the same soffice"
