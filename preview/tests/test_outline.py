"""Pin how a deck's outline (titles, kickers, sections, tree) is read and handed to the page.

Decks are built by hand as the smallest zip that holds what is read, the way
`test_notes.py` does. What matters: pages come out in the order of `p:sldIdLst`, a
section is PowerPoint's own `p14:sectionLst`, the tree is the toolkit's `pam:outline`
part (or, without it, the sections as one level), and nothing the file lacks raises.
"""

from __future__ import annotations

import zipfile

import pytest

from pptx_live_preview import outline
from pptx_live_preview import state as st
from pptx_live_preview.render import Rasterized

_NS = ('xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
       'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
       'xmlns:p14="http://schemas.microsoft.com/office/powerpoint/2010/main"')
_SLIDE_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"
_SECTION_URI = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"
_OUTLINE_NS = "urn:synforger:pptx-agent-maker:outline:1"


def _shape(name: str, words: str, *, ph: str | None = None, size: int | None = None) -> str:
    placeholder = f'<p:ph type="{ph}"/>' if ph else ""
    declared = f' sz="{size}"' if size else ""
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="{name}"/><p:cNvSpPr/><p:nvPr>{placeholder}</p:nvPr></p:nvSpPr>'
            f'<p:txBody><a:p><a:r><a:rPr lang="ja-JP"{declared}/><a:t>{words}</a:t></a:r></a:p></p:txBody></p:sp>')


def title(words: str, ph: str = "title") -> str:
    return _shape("Title 1", words, ph=ph)


def kicker(words: str) -> str:
    return _shape("pam:kicker:1", words, size=1200)


def text(words: str, size: int | None = None) -> str:
    return _shape("TextBox 2", words, size=size)


def build_deck(path, slides: list[str], sections: list[tuple[str, list[int]]] | None = None,
               *, first_id: int = 256, file_order: list[int] | None = None,
               outline_parts: dict[str, str] | None = None):
    """slides = shapes per page; sections = [(name, [slide ids])]; file_order shuffles the slide file numbers;
    outline_parts = {file under customXml/: its text}."""
    numbers = file_order or list(range(1, len(slides) + 1))
    ids = "".join(f'<p:sldId id="{first_id + i}" r:id="rId{i + 1}"/>' for i in range(len(slides)))
    listing = ""
    if sections is not None:
        body = "".join(
            f'<p14:section name="{name}" id="{{0000000{n}-0000-0000-0000-000000000000}}"><p14:sldIdLst>'
            + "".join(f'<p14:sldId id="{i}"/>' for i in members) + "</p14:sldIdLst></p14:section>"
            for n, (name, members) in enumerate(sections, start=1))
        listing = (f'<p:extLst><p:ext uri="{_SECTION_URI}"><p14:sectionLst>{body}</p14:sectionLst></p:ext></p:extLst>')
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("ppt/presentation.xml",
                    f'<?xml version="1.0"?><p:presentation {_NS}><p:sldIdLst>{ids}</p:sldIdLst>{listing}</p:presentation>')
        rows = "".join(f'<Relationship Id="rId{i + 1}" Type="{_SLIDE_TYPE}" Target="slides/slide{n}.xml"/>'
                       for i, n in enumerate(numbers))
        zf.writestr("ppt/_rels/presentation.xml.rels",
                    f'<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rows}</Relationships>')
        for shapes, n in zip(slides, numbers):
            zf.writestr(f"ppt/slides/slide{n}.xml",
                        f'<?xml version="1.0"?><p:sld {_NS}><p:cSld><p:spTree>{shapes}</p:spTree></p:cSld></p:sld>')
        for name, content in (outline_parts or {}).items():
            zf.writestr(f"customXml/{name}", content)
    return path


def outline_xml(body: str) -> str:
    return f'<?xml version="1.0"?><pam:outline xmlns:pam="{_OUTLINE_NS}">{body}</pam:outline>'


def slide(slide_id: int) -> str:
    return f'<pam:slide id="{slide_id}"/>'


def node(name: str, kind: str, *inner: str) -> str:
    return f'<pam:node name="{name}" kind="{kind}">{"".join(inner)}</pam:node>'


def page(position: int) -> dict:
    return {"page": position}


def branch(name: str, kind: str, *items: dict) -> dict:
    return {"name": name, "kind": kind, "items": list(items)}


# ---- sections -------------------------------------------------------------

def test_sections_give_each_name_first_page_and_page_count(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [title("A"), title("B"), title("C"), title("D")],
                      sections=[("Intro", [256, 257]), ("Results", [258, 259])])
    assert outline.read(pptx).sections == (outline.Section("Intro", 0, 2), outline.Section("Results", 2, 2))


def test_deck_without_sections_has_an_empty_list(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [title("A"), title("B")])
    assert outline.read(pptx).sections == ()


def test_a_section_skips_ids_that_name_no_page_and_one_with_none_is_dropped(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [title("A"), title("B"), title("C")],
                      sections=[("One", [256, 999]), ("Gone", [998]), ("Two", [257, 258])])
    assert outline.read(pptx).sections == (outline.Section("One", 0, 1), outline.Section("Two", 1, 2))


def test_sections_count_pages_by_slide_id_not_by_file_number(tmp_path):
    """The page order is the order of `p:sldIdLst`; a slide file's number says nothing about where it sits."""
    pptx = build_deck(tmp_path / "d.pptx", [title("first"), title("second"), title("third")],
                      sections=[("Head", [256]), ("Tail", [257, 258])], file_order=[3, 1, 2])
    read = outline.read(pptx)
    assert read.titles == ("first", "second", "third")
    assert read.sections == (outline.Section("Head", 0, 1), outline.Section("Tail", 1, 2))


# ---- the tree -------------------------------------------------------------

def test_tree_nests_chapters_and_parts_in_reading_order(tmp_path):
    body = (node("Cover", "group", slide(256), slide(257))
            + node("Speed", "chapter", slide(258), node("Method", "part", slide(259), slide(260)),
                   node("Breakdown", "part", slide(261))))
    pptx = build_deck(tmp_path / "d.pptx", [title(str(n)) for n in range(6)],
                      outline_parts={"item1.xml": outline_xml(body)})
    assert outline.read(pptx).tree == (
        branch("Cover", "group", page(0), page(1)),
        branch("Speed", "chapter", page(2), branch("Method", "part", page(3), page(4)),
               branch("Breakdown", "part", page(5))),
    )


def test_tree_is_found_in_whichever_custom_xml_part_holds_it(tmp_path):
    """The part's number is free; parts of other makers, and ones that do not parse, are passed over."""
    pptx = build_deck(tmp_path / "d.pptx", [title("A"), title("B")], outline_parts={
        "item1.xml": '<?xml version="1.0"?><other xmlns="urn:someone-else"><x/></other>',
        "item2.xml": "<<< not xml",
        "item7.xml": outline_xml(node("Only", "chapter", slide(256), slide(257))),
    })
    assert outline.read(pptx).tree == (branch("Only", "chapter", page(0), page(1)),)


def test_a_group_of_one_page_stays_a_node_in_the_tree_for_the_page_to_draw_as_a_page(tmp_path):
    """The reader keeps the toolkit's tree as written; the page list draws a one-page node as that page."""
    body = node("Cover", "group", slide(256)) + node("Body", "chapter", slide(257), slide(258))
    pptx = build_deck(tmp_path / "d.pptx", [title("A"), title("B"), title("C")],
                      outline_parts={"item1.xml": outline_xml(body)})
    assert outline.read(pptx).tree == (branch("Cover", "group", page(0)), branch("Body", "chapter", page(1), page(2)))


def test_tree_places_by_slide_id_not_by_file_number(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [title("first"), title("second"), title("third")],
                      file_order=[3, 1, 2],
                      outline_parts={"item1.xml": outline_xml(node("Tail", "chapter", slide(257), slide(258))
                                                              + node("Head", "chapter", slide(256)))})
    assert outline.read(pptx).tree == (
        branch("Tail", "chapter", page(1), page(2)), branch("Head", "chapter", page(0)))


def test_a_page_the_tree_leaves_out_is_added_to_the_root_after_the_rest(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [title("A"), title("B"), title("C")],
                      outline_parts={"item1.xml": outline_xml(node("Late", "chapter", slide(258)))})
    assert outline.read(pptx).tree == (branch("Late", "chapter", page(2)), page(0), page(1))


def test_tree_skips_ids_that_name_no_page_repeats_and_nodes_left_empty(tmp_path):
    body = (node("One", "chapter", slide(256), slide(999), slide(256))
            + node("Gone", "part", slide(998), node("Deeper", "part"))
            + node("Odd kind", "something-else", slide(257)))
    pptx = build_deck(tmp_path / "d.pptx", [title("A"), title("B")],
                      outline_parts={"item1.xml": outline_xml(body)})
    assert outline.read(pptx).tree == (
        branch("One", "chapter", page(0)), branch("Odd kind", "group", page(1)))


def test_tree_falls_back_to_the_sections_as_one_level(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [title("A"), title("B"), title("C"), title("D")],
                      sections=[("Intro", [256, 257]), ("Results", [258, 259])])
    assert outline.read(pptx).tree == (
        branch("Intro", "chapter", page(0), page(1)), branch("Results", "chapter", page(2), page(3)))


def test_a_tree_part_that_places_no_page_gives_way_to_the_sections(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [title("A"), title("B")], sections=[("Whole", [256, 257])],
                      outline_parts={"item1.xml": outline_xml(node("Lost", "chapter", slide(998)))})
    assert outline.read(pptx).tree == (branch("Whole", "chapter", page(0), page(1)),)


def test_a_deck_with_no_tree_and_no_sections_has_an_empty_tree(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [title("A"), title("B")])
    assert outline.read(pptx).tree == ()


def test_fitted_tree_cuts_pages_that_are_not_drawn_and_adds_drawn_ones_it_lacks():
    tree = (branch("One", "chapter", page(0), page(4)), branch("Two", "chapter", page(5)), page(1))
    assert outline.fitted_tree(tree, 3) == [branch("One", "chapter", page(0)), page(1), page(2)]
    assert outline.fitted_tree((), 3) == []
    assert outline.fitted_tree((branch("Cut", "chapter", page(7)),), 3) == []


# ---- titles ---------------------------------------------------------------

def test_title_comes_from_the_title_placeholder(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [
        text("big words", 6000) + title("Real title"),
        title("Cover", ph="ctrTitle"),
    ])
    assert outline.read(pptx).titles == ("Real title", "Cover")


def test_page_without_a_title_placeholder_is_called_by_its_largest_words(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [
        text("small", 1400) + text("the biggest", 4000) + text("middle", 2000),
        text("no size declared"),
    ])
    assert outline.read(pptx).titles == ("the biggest", "")


def test_a_kicker_is_not_taken_for_the_title_of_a_page_without_one(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [kicker("2-7 | Speed") + text("body", 1000)])
    assert outline.read(pptx).titles == ("body",)


def test_an_empty_title_placeholder_falls_back_to_the_largest_words(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [title("") + text("Fallback", 3000)])
    assert outline.read(pptx).titles == ("Fallback",)


# ---- kickers --------------------------------------------------------------

def test_kicker_is_the_shape_named_pam_kicker(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [
        kicker("2-7 | Speed and breakdown") + title("Speed"),
        title("No kicker here") + text("2-8 | not a kicker, the name does not say so"),
    ])
    read = outline.read(pptx)
    assert read.kickers == ("2-7 | Speed and breakdown", "")
    assert read.titles == ("Speed", "No kicker here")


# ---- files that cannot be read --------------------------------------------

def test_unreadable_files_give_an_empty_outline(tmp_path):
    junk = tmp_path / "junk.pptx"
    junk.write_bytes(b"not a zip")
    assert outline.read(junk) == outline.Outline()
    assert outline.read(tmp_path / "missing.pptx") == outline.Outline()


def test_a_slide_part_missing_from_the_zip_is_an_empty_page_not_an_error(tmp_path):
    pptx = build_deck(tmp_path / "d.pptx", [title("A"), title("B")])
    cut = tmp_path / "cut.pptx"
    with zipfile.ZipFile(pptx) as src, zipfile.ZipFile(cut, "w") as dst:
        for item in src.namelist():
            if item != "ppt/slides/slide1.xml":
                dst.writestr(item, src.read(item))
    read = outline.read(cut)
    assert read.titles == ("", "B")
    assert read.kickers == ("", "")


# ---- the payload the page receives ----------------------------------------

@pytest.fixture
def three_pages(monkeypatch):
    """Stand-ins for LibreOffice and pdftoppm that draw three pages."""
    def to_pdf(pptx, work_dir, profile):
        work_dir.mkdir(parents=True, exist_ok=True)
        pdf = work_dir / "deck.pdf"
        pdf.write_bytes(b"pdf")
        return pdf

    def rasterize(pdf, work_dir, dpi):
        pages, thumbs = [], []
        for i in range(1, 4):
            for folder, bucket in (("full", pages), ("small", thumbs)):
                (work_dir / folder).mkdir(parents=True, exist_ok=True)
                path = work_dir / folder / f"{i}.jpg"
                path.write_bytes(f"{folder}-{i}".encode())
                bucket.append(path)
        return Rasterized(pages=pages, thumbs=thumbs)

    monkeypatch.setattr(st, "to_pdf", to_pdf)
    monkeypatch.setattr(st, "rasterize", rasterize)


def test_detail_carries_titles_kickers_and_sections_as_long_as_the_pages(tmp_path, three_pages):
    pptx = build_deck(tmp_path / "d.pptx", [kicker("1-1 | In") + title("One"), title("Two"), title("Three")],
                      sections=[("Intro", [256, 257]), ("Rest", [258])])
    deck = st.DeckState(pptx, cache_dir=tmp_path / "cache")
    deck.rerender_if_stale(force=True)
    detail = deck.detail()
    assert detail["titles"] == ["One", "Two", "Three"]
    assert detail["kickers"] == ["1-1 | In", "", ""]
    assert detail["sections"] == [{"name": "Intro", "first": 0, "count": 2}, {"name": "Rest", "first": 2, "count": 1}]


def test_detail_carries_the_tree_with_every_drawn_page_once(tmp_path, three_pages):
    body = node("Intro", "chapter", slide(256), node("Part", "part", slide(257)))
    pptx = build_deck(tmp_path / "d.pptx", [title("One"), title("Two")],
                      outline_parts={"item1.xml": outline_xml(body)})
    deck = st.DeckState(pptx, cache_dir=tmp_path / "cache")
    deck.rerender_if_stale(force=True)
    assert deck.detail()["tree"] == [branch("Intro", "chapter", page(0), branch("Part", "part", page(1))), page(2)]


def test_detail_pads_titles_when_the_drawn_pages_outnumber_the_slides(tmp_path, three_pages):
    pptx = build_deck(tmp_path / "d.pptx", [title("Only")])
    deck = st.DeckState(pptx, cache_dir=tmp_path / "cache")
    deck.rerender_if_stale(force=True)
    detail = deck.detail()
    assert detail["titles"] == ["Only", "", ""]
    assert detail["kickers"] == ["", "", ""]
    assert detail["sections"] == []
    assert detail["tree"] == []


def test_detail_follows_a_rebuilt_deck(tmp_path, three_pages):
    pptx = build_deck(tmp_path / "d.pptx", [title("Old"), title("B"), title("C")])
    deck = st.DeckState(pptx, cache_dir=tmp_path / "cache")
    deck.rerender_if_stale(force=True)
    assert deck.detail()["sections"] == []

    build_deck(pptx, [title("New"), title("B"), title("C")], sections=[("Chapter", [256, 257, 258])])
    deck.rerender_if_stale(force=True)
    detail = deck.detail()
    assert detail["titles"][0] == "New"
    assert detail["sections"] == [{"name": "Chapter", "first": 0, "count": 3}]
    assert detail["tree"] == [branch("Chapter", "chapter", page(0), page(1), page(2))]
