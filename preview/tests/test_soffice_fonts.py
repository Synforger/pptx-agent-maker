"""On macOS, LibreOffice converts with the typefaces of the machine, so Japanese is drawn in letters, not boxes.

The fontconfig inside LibreOffice for macOS looks for its settings in a folder a Mac may not have, and then
knows only the typefaces LibreOffice carries. The preview hands it a settings file naming the machine's
folders, keeps one the environment already names, and adds nothing elsewhere than macOS.

A typeface the machine lacks (Meiryo) is drawn in a different typeface by each LibreOffice process, so on macOS
the profile's replacement table is written from `render.FONT_SUBSTITUTES`: the first candidate the machine has,
and no row for a family the machine has itself. The last two tests convert for real, where LibreOffice and
poppler are installed on a Mac.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import xml.etree.ElementTree as ElementTree

import pytest

from pptx_live_preview import render
from pptx_live_preview.render import RenderError, convert_to_pdfs, soffice_bin, soffice_environment


#: 本物の soffice の 1 回の変換は単独で約 8.5 秒、機械が重いと 19 秒 (12-20、1 分の負荷 16 / 8 コアの実測)。
#: 全体の上限 12 秒では負荷で落ちるので、重い時の実測の 2.5 倍を置く
SOFFICE_LIMIT_S = 45
pytestmark = pytest.mark.timeout(SOFFICE_LIMIT_S)
#: 同じ資料を何回変換して、毎回同じ書体で描かれるかを見る。何回も変換する試験の上限は、1 回の上限のこの倍
CONVERSIONS = 3


def _on(platform: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.delenv("FONTCONFIG_FILE", raising=False)


def test_on_macos_the_settings_name_the_folders_of_the_machine(tmp_path, monkeypatch):
    _on("darwin", monkeypatch)
    environment = soffice_environment(tmp_path / "profile")
    settings = environment["FONTCONFIG_FILE"]
    text = open(settings, encoding="utf-8").read()
    for folder in render.MACOS_FONT_FOLDERS:
        assert f"<dir>{folder}</dir>" in text
    assert "<cachedir>" in text
    assert settings.startswith(str(tmp_path))


def test_a_settings_file_the_environment_names_is_kept(tmp_path, monkeypatch):
    _on("darwin", monkeypatch)
    monkeypatch.setenv("FONTCONFIG_FILE", "/somewhere/fonts.conf")
    environment = soffice_environment(tmp_path / "profile")
    assert environment is None or environment["FONTCONFIG_FILE"] == "/somewhere/fonts.conf"


def test_elsewhere_than_macos_nothing_is_added(tmp_path, monkeypatch):
    _on("linux", monkeypatch)
    environment = soffice_environment(tmp_path / "profile")
    assert environment is None or "FONTCONFIG_FILE" not in environment


def _can_convert_here() -> bool:
    if sys.platform != "darwin" or shutil.which("pdffonts") is None:
        return False
    try:
        soffice_bin()
    except RenderError:
        return False
    return True


@pytest.mark.skipif(not _can_convert_here(), reason="LibreOffice and poppler on a Mac are needed")
def test_a_line_of_japanese_is_drawn_in_a_japanese_typeface(tmp_path, monkeypatch):
    monkeypatch.delenv("FONTCONFIG_FILE", raising=False)
    line = tmp_path / "line.txt"
    line.write_text("日本語の一行\n", encoding="utf-8")
    pdf = convert_to_pdfs([line], tmp_path / "out", tmp_path / "profile")[0]
    fonts = subprocess.run(["pdffonts", str(pdf)], capture_output=True, text=True, check=True).stdout
    assert "Hira" in fonts, fonts


def _written_rows(profile, installed, monkeypatch) -> dict[str, str]:
    """The table `soffice_environment` writes into `profile` on a Mac that has the families `installed`."""
    _on("darwin", monkeypatch)
    monkeypatch.setattr(render, "installed_families", lambda: frozenset(installed))
    soffice_environment(profile)
    return _rows_in(profile)


def _rows_in(profile) -> dict[str, str]:
    root = ElementTree.parse(profile / "user" / "registrymodifications.xcu").getroot()
    name = "{http://openoffice.org/2001/registry}name"
    rows = {}
    for node in root.iterfind("item/node"):
        values = {prop.get(name): prop.find("value").text for prop in node.iterfind("prop")}
        rows[values["ReplaceFont"]] = values["SubstituteFont"]
    return rows


def test_a_missing_family_is_drawn_in_the_first_candidate_the_machine_has(tmp_path, monkeypatch):
    rows = _written_rows(tmp_path / "profile", {"hiragino sans", "hiragino mincho pron"}, monkeypatch)
    assert rows["Meiryo"] == "Hiragino Sans"
    assert rows["MS Mincho"] == "Hiragino Mincho ProN"


def test_a_later_candidate_is_used_when_the_first_is_missing(tmp_path, monkeypatch):
    rows = _written_rows(tmp_path / "profile", {"hiragino kaku gothic pron"}, monkeypatch)
    assert rows["Meiryo"] == "Hiragino Kaku Gothic ProN"
    assert "MS Mincho" not in rows


def test_a_family_the_machine_has_gets_no_row(tmp_path, monkeypatch):
    rows = _written_rows(tmp_path / "profile", {"meiryo", "hiragino sans"}, monkeypatch)
    assert "Meiryo" not in rows and "MS Gothic" in rows


def test_without_fc_list_the_first_candidate_is_taken(tmp_path, monkeypatch):
    _on("darwin", monkeypatch)
    monkeypatch.setattr(render, "installed_families", lambda: None)
    soffice_environment(tmp_path / "profile")
    assert _rows_in(tmp_path / "profile")["Meiryo"] == "Hiragino Sans"


def test_other_settings_are_kept_and_an_earlier_table_is_replaced(tmp_path, monkeypatch):
    profile = tmp_path / "profile"
    (profile / "user").mkdir(parents=True)
    settings = profile / "user" / "registrymodifications.xcu"
    settings.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
        '<item oor:path="/org.openoffice.Setup/L10N"><prop oor:name="ooLocale" oor:op="fuse"><value>ja</value></prop></item>'
        '<item oor:path="/org.openoffice.Office.Common/Font/Substitution/FontPairs"><node oor:name="_0" oor:op="replace">'
        '<prop oor:name="ReplaceFont" oor:op="fuse"><value>Stale</value></prop></node></item></oor:items>\n',
        encoding="utf-8")
    rows = _written_rows(profile, {"hiragino sans"}, monkeypatch)
    assert "Stale" not in rows and rows["Meiryo"] == "Hiragino Sans"
    assert "<value>ja</value>" in settings.read_text(encoding="utf-8")
    first = settings.read_text(encoding="utf-8")
    soffice_environment(profile)
    assert settings.read_text(encoding="utf-8") == first


def test_elsewhere_than_macos_no_table_is_written(tmp_path, monkeypatch):
    _on("linux", monkeypatch)
    soffice_environment(tmp_path / "profile")
    assert not (tmp_path / "profile" / "user").exists()


def _can_convert_with_hiragino() -> bool:
    return _can_convert_here() and "hiragino sans" in (render.installed_families() or ())


@pytest.mark.timeout(SOFFICE_LIMIT_S * CONVERSIONS)
@pytest.mark.skipif(not _can_convert_with_hiragino(), reason="LibreOffice, poppler and Hiragino on a Mac are needed")
def test_a_typeface_the_machine_lacks_is_drawn_the_same_by_every_conversion(tmp_path, monkeypatch):
    monkeypatch.delenv("FONTCONFIG_FILE", raising=False)
    page = tmp_path / "meiryo.html"
    page.write_text('<html><body><p style="font-family: Meiryo">日本語の一行 and a line of Latin</p>'
                    '<p style="font-family: Meiryo; font-weight: bold">太い一行 bold</p></body></html>\n',
                    encoding="utf-8")
    drawn = []
    for attempt in range(CONVERSIONS):
        pdf = convert_to_pdfs([page], tmp_path / f"out{attempt}", tmp_path / "profile")[0]
        fonts = subprocess.run(["pdffonts", str(pdf)], capture_output=True, text=True, check=True).stdout
        drawn.append(sorted(line.split()[0].split("+")[-1] for line in fonts.splitlines()[2:]))
    assert drawn[0] and all(name.startswith("HiraginoSans") for name in drawn[0]), drawn
    assert drawn[1] == drawn[0] and drawn[2] == drawn[0], drawn


def _deck_naming(tmp_path, latin: str, east_asian: str):
    """A deck whose runs name `latin` for Latin text and `east_asian` for East Asian text, in a bold and a plain line."""
    from lxml import etree
    from pptx import Presentation
    from pptx.oxml.ns import qn

    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    for index, bold in enumerate((False, True)):
        box = slide.shapes.add_textbox(0, index * 1_000_000, 5_000_000, 900_000)
        run = box.text_frame.paragraphs[0].add_run()
        run.text, run.font.bold = "日本語の一行 and a line of Latin", bold
        for tag, face in (("a:latin", latin), ("a:ea", east_asian)):
            etree.SubElement(run._r.get_or_add_rPr(), qn(tag)).set("typeface", face)
    deck = tmp_path / "unknown.pptx"
    presentation.save(deck)
    return deck


@pytest.mark.timeout(SOFFICE_LIMIT_S * CONVERSIONS)
@pytest.mark.skipif(not _can_convert_with_hiragino(), reason="LibreOffice, poppler and Hiragino on a Mac are needed")
def test_typefaces_no_table_names_are_drawn_the_same_by_every_conversion(tmp_path, monkeypatch):
    pytest.importorskip("pptx")
    monkeypatch.delenv("FONTCONFIG_FILE", raising=False)
    deck = _deck_naming(tmp_path, "Zed Beta", "Qux Alpha")
    drawn = []
    for attempt in range(CONVERSIONS):
        pdf = convert_to_pdfs([deck], tmp_path / f"out{attempt}", tmp_path / "profile")[0]
        fonts = subprocess.run(["pdffonts", str(pdf)], capture_output=True, text=True, check=True).stdout
        drawn.append(sorted(line.split()[0].split("+")[-1] for line in fonts.splitlines()[2:]))
    assert any(name.startswith("HiraginoSans") for name in drawn[0]), drawn
    assert any(name.startswith("Arial") for name in drawn[0]), drawn
    assert drawn[1] == drawn[0] and drawn[2] == drawn[0], drawn
