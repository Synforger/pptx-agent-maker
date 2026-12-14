"""A deck as PowerPoint saves it after a person edits it: the specimen, and the edits made and saved the way PowerPoint saves.

`tests/review/test_every_edit.py` が使う見本の組み方。PowerPoint が保存する形の要点は 2 つ ― 頁の `p:sldId` の id は
動かしても変わらず、slide の部品の file 名は**表示の順で振り直される** (= 動かした頁の file 名が変わる)。
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.util import Pt

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from deck.test_deck import make_dot  # noqa: E402
from pptx_agent_maker import DEFAULT, Page  # noqa: E402
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402

TITLES = ["一", "二", "三", "四", "五"]


def specimen(where: Path) -> Path:
    """A deck of 5 pages, each with a picture and a table of 3 rows by 3 columns, and the small words of a condition and a source."""
    make_dot()
    deck = new_deck()
    for title in TITLES:
        page = Page(f"{title}の頁", condition=f"{title}の条件", footer=f"{title}の出所")
        left, right = page.body.columns(2, gap=DEFAULT.spacing.gap_m)
        page.figure(left, REPO / "tests" / "data" / "dot.png", 1.0, caption=f"{title}の図")
        page.table(right, [["項目", "値", "備考"], ["○", f"{title}x", "1"], ["×", f"{title}y", "2"]])
        add_page(deck, page.build())
    return save(deck, where)


def edit(built: Path, saved: Path, *, cells: dict[int, dict[tuple[int, int], str]] | None = None,
         words: dict[str, str] | None = None, move: tuple[int, int] | None = None,
         picture: tuple[int, tuple[float, float, float, float]] | None = None) -> Path:
    """The built deck edited and saved as PowerPoint saves it.

    `cells` は頁 (1 から) -> {(行, 列): 新しい字}、`words` は run の字の置き換え、`move` は (今の頁, 動かした先の頁)、
    `picture` は (頁, 左・上・幅・高さの増分 pt) で、その頁の絵 1 枚の枠を動かす。
    """
    presentation = Presentation(str(built))
    slides = list(presentation.slides)
    for page, replaced in (cells or {}).items():
        table = next(shape.table for shape in slides[page - 1].shapes if shape.has_table)
        for (row, column), text in replaced.items():
            table.cell(row - 1, column - 1).text_frame.paragraphs[0].runs[0].text = text
    for shape in (shape for slide in slides for shape in slide.shapes if shape.has_text_frame):
        for run in (run for paragraph in shape.text_frame.paragraphs for run in paragraph.runs):
            run.text = (words or {}).get(run.text, run.text)
    if picture:
        page, (left, top, width, height) = picture
        shape = next(shape for shape in slides[page - 1].shapes if shape.shape_type == 13)
        shape.left, shape.top = shape.left + Pt(left), shape.top + Pt(top)
        shape.width, shape.height = shape.width + Pt(width), shape.height + Pt(height)
    if move:
        listed = presentation.slides._sldIdLst
        moved = list(listed)[move[0] - 1]
        listed.remove(moved)
        listed.insert(move[1] - 1, moved)
    presentation.save(str(saved))
    return renumbered(saved)


def renumbered(deck: Path) -> Path:
    """The deck with its slide files named by the order the deck shows them, the way PowerPoint writes them (= the ids of the pages stay)."""
    with zipfile.ZipFile(deck) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    relationships = members["ppt/_rels/presentation.xml.rels"].decode("utf-8")
    file_of = dict(re.findall(r'Id="(rId\d+)"[^>]*Target="slides/(slide\d+\.xml)"', relationships))
    shown = [file_of[rid] for rid in re.findall(r'<p:sldId\b[^>]*r:id="(rId\d+)"', members["ppt/presentation.xml"].decode("utf-8"))]
    new_name = {old: f"slide{position}.xml" for position, old in enumerate(shown, start=1)}

    def rename(text: str) -> str:
        return re.sub(r"slides/slide\d+\.xml", lambda found: f"slides/{new_name[found.group(0)[len('slides/'):]]}", text)

    with zipfile.ZipFile(deck, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, body in members.items():
            if name.endswith((".rels", "[Content_Types].xml")):
                body = rename(body.decode("utf-8")).encode("utf-8")
            archive.writestr(_renamed_member(name, new_name), body)
    return deck


def _renamed_member(name: str, new_name: dict[str, str]) -> str:
    """The member's own name, when it is a slide or the relationships of one."""
    found = re.fullmatch(r"ppt/slides/(_rels/)?(slide\d+\.xml)(\.rels)?", name)
    if not found:
        return name
    return f"ppt/slides/{found.group(1) or ''}{new_name[found.group(2)]}{found.group(3) or ''}"


def with_new_page_ids(deck: Path) -> Path:
    """The deck with every `p:sldId` id changed (= what a deck looks like when its pages were rebuilt and so no id says which page is which)."""
    with zipfile.ZipFile(deck) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    text = members["ppt/presentation.xml"].decode("utf-8")
    members["ppt/presentation.xml"] = re.sub(
        r'(<p:sldId\b[^>]*?\bid=")(\d+)"', lambda found: f'{found.group(1)}{int(found.group(2)) + 1000}"', text).encode("utf-8")
    with zipfile.ZipFile(deck, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, body in members.items():
            archive.writestr(name, body)
    return deck
