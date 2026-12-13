"""Pictures of some of the pages of a PDF: the pages asked for, small and full size, and a PDF that is not the deck is refused.

poppler is started for real on a PDF written here by hand, so this runs wherever poppler is; LibreOffice is not needed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pptx_live_preview import render
from pptx_live_preview.render import RenderError, pdfinfo_bin, pdftoppm_bin

#: Pages of the PDFs here: enough that several ranges are asked for at once.
PAGES = 12
#: Small, since only that the pictures are made matters.
DPI = 20


def _has_poppler() -> bool:
    try:
        pdftoppm_bin(), pdfinfo_bin()
    except RenderError:
        return False
    return True


needs_poppler = pytest.mark.skipif(not _has_poppler(), reason="poppler is needed")


def _pdf(path: Path, pages: int) -> Path:
    """A PDF of `pages` blank pages, written by hand."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>",
               f"<< /Type /Pages /Kids [{' '.join(f'{3 + n} 0 R' for n in range(pages))}] /Count {pages} >>"]
    objects += ["<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 100] >>"] * pages
    body, offsets = "%PDF-1.4\n", []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(body.encode()))
        body += f"{number} 0 obj\n{content}\nendobj\n"
    xref = len(body.encode())
    body += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    body += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    path.write_bytes(body.encode())
    return path


@needs_poppler
def test_only_the_pages_asked_for_are_drawn_each_in_both_sizes(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path / "deck.pdf", PAGES)
    drawn = render.rasterize(pdf, tmp_path / "work", DPI, pages=[7, 0, 1, 11])
    assert [path.name for path in drawn.pages] == ["page-01.jpg", "page-02.jpg", "page-08.jpg", "page-12.jpg"]
    assert [path.name for path in drawn.thumbs] == ["thumb-01.jpg", "thumb-02.jpg", "thumb-08.jpg", "thumb-12.jpg"]
    assert sorted(path.name for path in (tmp_path / "work" / "full").glob("*.jpg")) == [path.name for path in drawn.pages]


@needs_poppler
def test_every_page_is_drawn_when_none_are_asked_for(tmp_path: Path) -> None:
    drawn = render.rasterize(_pdf(tmp_path / "deck.pdf", PAGES), tmp_path / "work", DPI)
    assert len(drawn.pages) == len(drawn.thumbs) == PAGES


@needs_poppler
def test_no_pages_asked_for_draws_none(tmp_path: Path) -> None:
    drawn = render.rasterize(_pdf(tmp_path / "deck.pdf", PAGES), tmp_path / "work", DPI, pages=[])
    assert drawn.pages == [] and drawn.thumbs == []


@needs_poppler
def test_a_pdf_with_other_pages_than_the_deck_is_refused(tmp_path: Path) -> None:
    pdf = _pdf(tmp_path / "deck.pdf", PAGES)
    with pytest.raises(RenderError, match="not the"):
        render.rasterize(pdf, tmp_path / "work", DPI, pages=[0], expected=PAGES + 1)
    render.rasterize(pdf, tmp_path / "again", DPI, pages=[0], expected=PAGES)


@needs_poppler
def test_a_page_the_pdf_does_not_have_is_refused(tmp_path: Path) -> None:
    with pytest.raises(RenderError, match="fewer pages"):
        render.rasterize(_pdf(tmp_path / "deck.pdf", PAGES), tmp_path / "work", DPI, pages=[PAGES])


def test_the_ranges_asked_of_poppler_cover_the_pages_wanted_and_no_others() -> None:
    wanted = [0, 1, 2, 5, 6, 9, 20, 21, 22, 23, 24, 25]
    covered = [page - 1 for first, last in render._runs(wanted) for page in range(first, last + 1)]
    assert covered == wanted
