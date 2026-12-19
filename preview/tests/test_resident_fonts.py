"""The typefaces a deck names reach LibreOffice's replacement table: read from the deck, added once, and a resident soffice restarts for them.

A deck's names come from its theme, pages, layouts and masters. A name the machine lacks that `FONT_SUBSTITUTES` and
LibreOffice do not answer gets a row (= Hiragino for a name an East Asian run uses, Arial for the others); the rows
stay in the profile. A resident soffice reads its settings as it starts, so it is started again only for a request that
brings a new row (= the decks of one request are learned together, before the first is drawn), and left running for the rest. LibreOffice is swapped for the small script of `test_converter`.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pytest
from test_converter import _starts, fake_soffice, resident  # noqa: F401  (= fixtures)

from pptx_live_preview import render
from pptx_live_preview.font_names import deck_fonts
from pptx_live_preview.render import deck_font_rows, font_rows, new_font_rows, soffice_environment

INSTALLED = frozenset({"hiragino sans", "hiragino kaku gothic pron", "arial", "helvetica"})


def _slide(*runs: str) -> str:
    return "<p:sld>" + "".join(f"<a:r><a:rPr>{run}</a:rPr></a:r>" for run in runs) + "</p:sld>"


def _typeface(tag: str, name: str) -> str:
    return f'<a:{tag} typeface="{name}"/>'


def _deck(folder: Path, name: str = "deck", *, slide: str = "", theme: str = "", master: str = "") -> Path:
    deck = folder / f"{name}.pptx"
    with zipfile.ZipFile(deck, "w") as archive:
        archive.writestr("ppt/slides/slide1.xml", slide or _slide())
        archive.writestr("ppt/theme/theme1.xml", theme or "<a:theme/>")
        archive.writestr("ppt/slideMasters/slideMaster1.xml", master or "<p:sldMaster/>")
    return deck


def _on_a_mac(monkeypatch: pytest.MonkeyPatch, installed: frozenset[str] | None = INSTALLED) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(render, "installed_families", lambda: installed)
    monkeypatch.setattr(render, "soffice_bin", lambda: "/nowhere/soffice")
    monkeypatch.setattr(render, "has_libreoffice_answer", lambda name, present, soffice: name == "Calibri")


def test_the_names_a_deck_uses_are_read_from_its_runs_theme_and_masters(tmp_path: Path) -> None:
    theme = ("<a:theme><a:fontScheme><a:majorFont>" + _typeface("latin", "Major Face") + _typeface("ea", "")
             + '<a:font script="Jpan" typeface="Script Face"/></a:majorFont><a:minorFont>'
             + _typeface("latin", "+mn-lt") + _typeface("ea", "Minor East") + "</a:minorFont></a:fontScheme>"
             + "<a:objectDefaults>" + _typeface("latin", "Default Face") + "</a:objectDefaults></a:theme>")
    slide = _slide(_typeface("latin", "Run Latin") + _typeface("ea", "Run East") + _typeface("cs", "Run Complex"))
    fonts = deck_fonts(_deck(tmp_path, slide=slide, theme=theme, master=_slide(_typeface("latin", "A &amp; B"))))
    assert fonts.east_asian == {"Minor East", "Run East"}
    assert fonts.latin == {"Major Face", "Run Latin", "Run Complex", "A & B"}


def test_a_name_an_east_asian_run_uses_is_east_asian_even_where_a_latin_run_uses_it_too(tmp_path: Path) -> None:
    slide = _slide(_typeface("latin", "Both") + _typeface("ea", "Both"))
    fonts = deck_fonts(_deck(tmp_path, slide=slide))
    assert fonts.east_asian == {"Both"} and fonts.latin == frozenset()


@pytest.mark.parametrize("content", [b"not a zip at all", b""])
def test_a_deck_that_cannot_be_read_names_nothing(tmp_path: Path, content: bytes) -> None:
    broken = tmp_path / "broken.pptx"
    broken.write_bytes(content)
    assert deck_fonts(broken).names == frozenset()
    assert deck_fonts(tmp_path / "missing.pptx").names == frozenset()


def test_a_typeface_with_no_answer_goes_to_hiragino_for_east_asian_and_arial_for_the_rest(tmp_path, monkeypatch) -> None:
    _on_a_mac(monkeypatch)
    slide = _slide(_typeface("latin", "Bar Sans") + _typeface("ea", "Foo Gothic"))
    assert deck_font_rows(deck_fonts(_deck(tmp_path, slide=slide)), INSTALLED) == {
        "Foo Gothic": "Hiragino Sans", "Bar Sans": "Arial"}


def test_no_row_is_made_for_a_name_the_machine_the_table_or_libreoffice_answers(tmp_path, monkeypatch) -> None:
    _on_a_mac(monkeypatch)
    slide = _slide("".join(_typeface("latin", name) for name in ("Arial", "Meiryo", "Calibri", "Left Over")))
    assert deck_font_rows(deck_fonts(_deck(tmp_path, slide=slide)), INSTALLED) == {"Left Over": "Arial"}


def test_helvetica_is_the_second_choice_and_a_name_with_no_candidate_gets_no_row(tmp_path, monkeypatch) -> None:
    deck = _deck(tmp_path, slide=_slide(_typeface("latin", "Bar Sans") + _typeface("ea", "Foo Gothic")))
    fonts = deck_fonts(deck)
    assert deck_font_rows(fonts, frozenset({"helvetica", "hiragino sans"})) == {
        "Foo Gothic": "Hiragino Sans", "Bar Sans": "Helvetica"}
    assert deck_font_rows(fonts, frozenset({"menlo"})) == {}
    assert deck_font_rows(fonts, None) == {}


def test_rows_stay_in_the_profile_and_a_name_met_before_adds_nothing(tmp_path, monkeypatch) -> None:
    _on_a_mac(monkeypatch)
    profile = tmp_path / "profile"
    deck = _deck(tmp_path, slide=_slide(_typeface("ea", "Foo Gothic")))
    assert new_font_rows(profile, [deck]) == {"Foo Gothic": "Hiragino Sans"}
    soffice_environment(profile, [deck])
    settings = profile / "user" / "registrymodifications.xcu"
    written = settings.read_text(encoding="utf-8")
    assert new_font_rows(profile, [deck]) == {}
    soffice_environment(profile, [deck])
    assert settings.read_text(encoding="utf-8") == written, "the second time writes nothing"
    assert font_rows(profile)["Foo Gothic"] == "Hiragino Sans" and "Meiryo" in font_rows(profile)
    other = _deck(tmp_path, "other", slide=_slide(_typeface("latin", "Bar Sans")))
    soffice_environment(profile, [other])
    assert {"Foo Gothic", "Bar Sans", "Meiryo"} <= font_rows(profile).keys(), "rows add up"


def test_a_deck_that_cannot_be_read_still_gets_its_environment(tmp_path, monkeypatch) -> None:
    _on_a_mac(monkeypatch)
    broken = tmp_path / "broken.pptx"
    broken.write_bytes(b"nothing")
    soffice_environment(tmp_path / "profile", [broken])
    assert "Meiryo" in font_rows(tmp_path / "profile")


def test_nothing_is_learned_elsewhere_than_macos(tmp_path, monkeypatch) -> None:
    _on_a_mac(monkeypatch)
    monkeypatch.setattr(sys, "platform", "linux")
    deck = _deck(tmp_path, slide=_slide(_typeface("ea", "Foo Gothic")))
    assert new_font_rows(tmp_path / "profile", [deck]) == {}


def _convert(resident, folder: Path, deck: Path) -> None:
    resident.convert([deck], folder, folder / "profile-0")


def test_a_resident_soffice_starts_again_only_for_a_deck_that_brings_a_new_row(
        resident, short_folder: Path, fake_soffice: Path, monkeypatch) -> None:  # noqa: F811
    _on_a_mac(monkeypatch)
    plain = _deck(short_folder, "plain")
    named = _deck(short_folder, "named", slide=_slide(_typeface("ea", "Foo Gothic")))
    _convert(resident, short_folder, plain)
    group = resident.process_id
    _convert(resident, short_folder, plain)
    assert resident.process_id == group, "a deck with no new name keeps the soffice"
    _convert(resident, short_folder, named)
    restarted = resident.process_id
    assert restarted not in (None, group), "a new name starts a fresh soffice"
    _convert(resident, short_folder, named)
    _convert(resident, short_folder, plain)
    assert resident.process_id == restarted, "the name is met now, so the soffice stays"
    table = font_rows(short_folder / "profile-resident")
    assert table["Foo Gothic"] == "Hiragino Sans"


def test_two_decks_of_one_request_that_bring_new_names_are_drawn_by_one_soffice(
        resident, short_folder: Path, fake_soffice: Path, monkeypatch) -> None:  # noqa: F811
    _on_a_mac(monkeypatch)
    before = _deck(short_folder, "before", slide=_slide(_typeface("ea", "Foo Gothic")))
    after = _deck(short_folder, "after", slide=_slide(_typeface("latin", "Bar Sans")))
    pdfs = resident.convert([before, after], short_folder, short_folder / "profile-0")
    assert [pdf.name for pdf in pdfs] == ["before.pdf", "after.pdf"]
    assert _starts(fake_soffice) == 1, "learned deck by deck, the second name would end the soffice that drew the first"
    assert {"Foo Gothic", "Bar Sans"} <= font_rows(short_folder / "profile-resident").keys()
