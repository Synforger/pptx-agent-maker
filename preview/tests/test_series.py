"""Which decks of the list are versions of one deck: the key the editor gives, else the cover and chapters, in the list.

pytest runs it. The editor here is a fake that knows two rounds of one deck.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from test_page_move import PAGES, Ask, serving

from pptx_live_preview import state as st
from pptx_live_preview.outline import Outline
from pptx_live_preview.render import Rasterized
from pptx_live_preview.series import series_of
from pptx_live_preview.server import QuietThreadingHTTPServer, make_handler

CHAPTERS = ({"name": "Background", "kind": "chapter", "items": [{"page": 1}]},
            {"name": "Result", "kind": "chapter", "items": [{"page": 2}]}, {"page": 3})


def outline(title: str = "Quarterly report", tree: tuple = CHAPTERS) -> Outline:
    return Outline(titles=(title, "Background", "Result"), tree=tree)


class KnowingEditor:
    """Knows the two rounds `w1` and `w2` as one deck."""

    def series(self, pptx: Path) -> str | None:
        return "round:w1" if pptx.stem in ("w1", "w2") else None


class FailingEditor:
    def series(self, pptx: Path) -> str | None:
        raise OSError("the project cannot be read")


def test_the_editor_names_the_series_of_the_decks_it_knows():
    assert series_of(Path("w1.pptx"), outline(), KnowingEditor()) == "round:w1"
    assert series_of(Path("w2.pptx"), outline("Another title"), KnowingEditor()) == "round:w1"


def test_a_deck_the_editor_does_not_know_is_told_by_its_cover_and_chapters():
    first = series_of(Path("a.pptx"), outline(), KnowingEditor())
    second = series_of(Path("b.pptx"), outline(), None)
    assert first == second and first.startswith("outline:")


def test_decks_with_another_cover_or_other_chapters_are_not_one_series():
    keys = {series_of(Path("a.pptx"), found, None) for found in (
        outline(), outline("Annual report"), outline(tree=CHAPTERS[:1]))}
    assert len(keys) == 3


def test_a_deck_with_no_cover_and_no_chapters_has_no_series():
    assert series_of(Path("a.pptx"), Outline(), None) is None


def test_an_editor_that_cannot_read_the_project_leaves_the_deck_to_its_outline():
    assert series_of(Path("w1.pptx"), outline(), FailingEditor()).startswith("outline:")


def test_an_editor_with_no_series_is_asked_nothing():
    class Older:
        def editable(self, pptx: Path) -> bool:
            return True

    assert series_of(Path("a.pptx"), outline(), Older()).startswith("outline:")  # type: ignore[arg-type]


@pytest.fixture
def two_rounds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A folder of the decks w1 and w2 and one more, drawn, behind a server whose editor knows the rounds."""
    def fake_to_pdf(pptx: Path, work_dir: Path, profile: Path) -> Path:
        pdf = work_dir / "deck.pdf"
        pdf.write_bytes(pptx.read_bytes())
        return pdf

    def fake_rasterize(pdf: Path, work_dir: Path, dpi: int) -> Rasterized:
        pages = []
        for index, name in enumerate(pdf.read_text().split()):
            picture = work_dir / f"page-{index}.jpg"
            picture.write_text(f"page {name}")
            pages.append(picture)
        return Rasterized(pages=pages, thumbs=pages)

    monkeypatch.setattr(st, "to_pdf", fake_to_pdf)
    monkeypatch.setattr(st, "rasterize", fake_rasterize)
    folder = tmp_path / "decks"
    folder.mkdir()
    for name in ("w1", "w2", "other"):
        (folder / f"{name}.pptx").write_text(" ".join(PAGES))
    found = st.DeckSet(folder)
    found.rescan_and_rerender(force=True)
    found.deck("w1").outline = outline("四半期報告")
    yield from serving(QuietThreadingHTTPServer(("127.0.0.1", 0), make_handler(found, KnowingEditor())))


def test_the_list_carries_the_series_of_each_deck(two_rounds: Ask):
    listed = {deck["name"]: deck["series"] for deck in two_rounds("/api/decks")[1]}
    assert listed == {"w1": "round:w1", "w2": "round:w1", "other": None}


def test_the_list_carries_the_title_of_the_first_page_of_each_deck(two_rounds: Ask):
    listed = {deck["name"]: deck["title"] for deck in two_rounds("/api/decks")[1]}
    assert listed == {"w1": "四半期報告", "w2": "", "other": ""}
