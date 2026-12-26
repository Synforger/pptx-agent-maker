"""Properties of the file that speak of pages the deck does not have.

`app.xml` は頁の題の一覧と枚数を持つ。画面には出ないので、前の資料の題が残ったまま別の相手へ渡っても、頁を
見ている限り気づけない。読むのは題の一覧と枚数だけで、当たるのは、どの頁の字にも無い題と、実際と違う枚数。

⚠ **人が PowerPoint で保存し直した資料は当てない。**PowerPoint は `app.xml` を自分で書き直し、書体やテーマの
名前も同じ一覧に並べる (= どこからが頁の題かは `HeadingPairs` の順と数が決める)。題の無い頁には自分の決まった
語を入れる。空白と改行の違いは同じ字と読む。案件で外すなら `[checks] stale_properties = false`。
"""

from __future__ import annotations

import posixpath
import re
import zipfile
from pathlib import Path

from lxml import etree

from ..finding import Finding
from ..._common.slide import read
from ..._common.xml_part import load_part_text

NAME = "stale_properties"
APP_NS = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
VT_NS = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
_CUSTOM_SHOWS = re.compile(rb"<p:custShowLst\b")
#: PowerPoint が題の無い頁に入れる語 (= 表示の言語ごと。空白を抜いて比べる)
UNTITLED = frozenset("".join(words.split()) for words in (
    "PowerPoint Presentation", "PowerPoint プレゼンテーション", "PowerPoint 演示文稿", "PowerPoint 簡報",
    "PowerPoint 프레젠테이션", "PowerPoint-Präsentation", "Présentation PowerPoint", "Presentación de PowerPoint",
    "Presentazione standard di PowerPoint", "Apresentação do PowerPoint", "PowerPoint-presentatie"))


def run(deck: Path, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    with zipfile.ZipFile(deck) as archive:
        app = _app(archive)
        custom_shows = bool(_CUSTOM_SHOWS.search(archive.read("ppt/presentation.xml")))
    if app is None:
        return []
    groups = [int(number.text or 0) for number in app.iterfind(f"{{{APP_NS}}}HeadingPairs//{{{VT_NS}}}i4")]
    if not groups:
        return []
    # 頁の題は最後の組。目的別スライドショーの在る資料は、その名前の組がさらに後ろに付く
    titles_at = len(groups) - (2 if custom_shows and len(groups) > 1 else 1)
    listed = [entry.text or "" for entry in app.iterfind(f"{{{APP_NS}}}TitlesOfParts//{{{VT_NS}}}lpstr")]
    first = sum(groups[:titles_at])
    pages = read(deck)
    # 頁の上の問題ではないので頁番号は 0 (= デッキ全体)
    findings = []
    said = app.findtext(f"{{{APP_NS}}}Slides")
    if said is not None and int(said) != len(pages):
        findings.append(Finding(NAME, 0, f"docProps says {int(said)} slides",
                                f"the deck has {len(pages)} — the properties were left from another deck"))
    words = ["".join("".join(page.texts()).split()) for page in pages]
    for title in listed[first:first + groups[titles_at]]:
        bare = "".join(title.split())
        if bare and bare not in UNTITLED and not any(bare in page for page in words):
            findings.append(Finding(NAME, 0, title.strip()[:60],
                                    "a page title in docProps that no page says — left from another deck"))
    return findings


def _app(archive: zipfile.ZipFile) -> etree._Element | None:
    """The extended properties the package points at (= None when it has none)."""
    for relationship in load_part_text(archive.read("_rels/.rels")):
        if relationship.get("Type", "").endswith("/extended-properties"):
            name = posixpath.normpath(relationship.get("Target", "").lstrip("/"))
            return load_part_text(archive.read(name)) if name in archive.namelist() else None
    return None
