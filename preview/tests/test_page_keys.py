"""The key of a page: the same for a page drawn as the same picture, different for a page whose picture is not.

A key is made of everything that decides a page's picture (its slide, what the slide points to, the number it prints,
what is true of the whole deck, the settings it is drawn with) and of nothing that does not (its place among the
pages, the names its pictures are stored under, the spreadsheet behind a chart). Where a picture depends on what is
not in the file, there is no key. Each of these was measured with LibreOffice before it was written down here.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches
from reuse_decks import (LAYOUT, MASTER, edit_parts, make_deck, page_part, picture, replaced_in, with_field_box,
                         without_the_number_in)

from pptx_live_preview.pages import page_keys
from pptx_live_preview.render import prepare_deck, read_numbering

CONTEXT = "200/64/r4"


def _keys(deck: Path, context: str = CONTEXT) -> tuple[str | None, ...]:
    numbering = read_numbering(deck)
    assert numbering is not None
    keys = page_keys(prepare_deck(deck, deck.parent / "prepared"), numbering, context)
    assert keys is not None
    return keys


def _reordered(deck: Path, order: list[int]) -> Path:
    """The deck with its pages in another order (= the list of slides in `presentation.xml`)."""
    with zipfile.ZipFile(deck) as archive:
        presentation = archive.read("ppt/presentation.xml").decode("utf-8")
    entries = re.findall(r"<p:sldId [^>]*/>", presentation)
    moved = "".join(entries[position] for position in order)
    text = re.sub(r"<p:sldIdLst>.*?</p:sldIdLst>", lambda _: f"<p:sldIdLst>{moved}</p:sldIdLst>", presentation, flags=re.S)
    return edit_parts(deck, lambda name, data: text.encode("utf-8") if name == "ppt/presentation.xml" else data)


def test_a_deck_has_the_same_keys_each_time_they_are_worked_out(tmp_path: Path) -> None:
    deck = make_deck(tmp_path / "deck.pptx", ["one", "two", "three"])
    assert _keys(deck) == _keys(deck) and len(set(_keys(deck))) == 3


def test_pages_moved_keep_their_keys_where_no_page_prints_the_number_it_stands_at(tmp_path: Path) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two", "three", "four"]))
    before = _keys(deck)
    after = _keys(_reordered(deck, [2, 0, 1, 3]))
    assert after == (before[2], before[0], before[1], before[3])


def test_a_page_that_prints_the_number_it_stands_at_has_a_key_that_holds_the_number(tmp_path: Path) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two", "three", "four"]))
    with_field_box(deck, MASTER, "slidenum")
    before = _keys(deck)
    after = _keys(_reordered(deck, [1, 0, 2, 3]))
    assert after[0] != before[1] and after[1] != before[0], "the two pages that changed places print other numbers"
    assert after[2:] == before[2:], "a page that did not move prints what it printed"


def test_a_number_box_on_a_layout_is_on_the_pages_of_that_layout(tmp_path: Path) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two"]))
    with_field_box(deck, LAYOUT, "slidenum")
    before = _keys(deck)
    after = _keys(_reordered(deck, [1, 0]))
    assert after[0] != before[1] and after[1] != before[0]


def test_a_number_in_a_placeholder_of_the_master_is_not_on_a_page_that_has_none_of_its_own(tmp_path: Path) -> None:
    deck = make_deck(tmp_path / "deck.pptx", ["one", "two", "three"])  # the default master has a number placeholder
    before = _keys(deck)
    assert _keys(_reordered(deck, [1, 0, 2])) == (before[1], before[0], before[2])


def test_changing_the_words_of_one_page_changes_the_key_of_that_page_only(tmp_path: Path) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two", "three"]))
    before = _keys(deck)
    replaced_in(deck, page_part(1), b">two<", b">TWO<")
    after = _keys(deck)
    assert (after[0], after[2]) == (before[0], before[2]) and after[1] != before[1]


def test_a_picture_is_taken_for_what_it_holds_and_not_for_the_name_it_is_stored_under(tmp_path: Path) -> None:
    red, blue = picture("red"), picture("blue")
    first = without_the_number_in(make_deck(tmp_path / "first.pptx", ["a", "b"], pictures={0: red, 1: blue}))
    second = without_the_number_in(make_deck(tmp_path / "second.pptx", ["b", "a"], pictures={0: blue, 1: red}))
    one, other = _keys(first), _keys(second)
    assert one[0] != one[1]
    assert other == (one[1], one[0]), "a deck built again names its pictures in the order it meets them"


def test_changing_a_picture_changes_the_key_of_the_page_that_has_it_only(tmp_path: Path) -> None:
    before = _keys(without_the_number_in(make_deck(tmp_path / "a.pptx", ["a", "b"], pictures={0: picture("red"), 1: picture("blue")})))
    after = _keys(without_the_number_in(make_deck(tmp_path / "b.pptx", ["a", "b"], pictures={0: picture("red"), 1: picture("green")})))
    assert after[0] == before[0] and after[1] != before[1]


def test_changing_the_master_changes_every_key(tmp_path: Path) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two"]))
    before = _keys(deck)
    replaced_in(deck, "ppt/theme/theme1.xml", b'name="Office Theme"', b'name="Another Theme"')
    after = _keys(deck)
    assert all(new != old for new, old in zip(after, before))


def test_changing_what_is_true_of_the_whole_deck_such_as_the_size_of_a_slide_changes_every_key(tmp_path: Path) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two"]))
    before = _keys(deck)
    replaced_in(deck, "ppt/presentation.xml", b'<p:sldSz cx="9144000"', b'<p:sldSz cx="9144001"')
    assert all(new != old for new, old in zip(_keys(deck), before))


def test_the_spreadsheet_behind_a_chart_is_not_in_the_key_and_the_numbers_of_the_chart_are(tmp_path: Path) -> None:
    prs = Presentation()
    data = CategoryChartData()
    data.categories = ["a", "b"]
    data.add_series("s", (1, 2))
    prs.slides.add_slide(prs.slide_layouts[6]).shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1), Inches(4), Inches(3), data)
    deck = tmp_path / "deck.pptx"
    prs.save(deck)
    before = _keys(deck)
    edit_parts(deck, lambda name, data: data + b"\x00" if name.startswith("ppt/embeddings/") else data)
    assert _keys(deck) == before, "a deck built again writes the spreadsheet anew, with the time in it"
    edit_parts(deck, lambda name, data: data.replace(b"<c:v>2</c:v>", b"<c:v>3</c:v>") if name.startswith("ppt/charts/chart") else data)
    assert _keys(deck) != before


@pytest.mark.parametrize("kind", ["datetime1", "datetime4", "datetimeFigureOut"])
def test_a_page_that_prints_the_date_has_no_key_and_the_others_have(tmp_path: Path, kind: str) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two", "three"]))
    with_field_box(deck, page_part(1), kind)
    keys = _keys(deck)
    assert keys[1] is None and keys[0] is not None and keys[2] is not None


def test_a_date_on_the_master_outside_a_placeholder_is_on_every_page_so_no_page_has_a_key(tmp_path: Path) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two"]))
    with_field_box(deck, MASTER, "datetime1")
    assert _keys(deck) == (None, None)


def test_the_date_placeholders_of_the_master_and_the_layouts_are_not_on_a_page(tmp_path: Path) -> None:
    """The default template has them; they are drawn only on a slide that has the placeholder."""
    deck = make_deck(tmp_path / "deck.pptx", ["one", "two"])
    with zipfile.ZipFile(deck) as archive:
        assert b'type="datetime' in archive.read(MASTER) or b"datetimeFigureOut" in archive.read(MASTER)
    assert all(key is not None for key in _keys(deck))


def test_a_picture_linked_from_outside_the_file_makes_the_page_one_that_is_always_drawn(tmp_path: Path) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two"], pictures={0: picture("red")}))
    with zipfile.ZipFile(deck) as archive:
        rels = archive.read("ppt/slides/_rels/slide1.xml.rels").decode("utf-8")
    linked = re.sub(r'(<Relationship [^>]*relationships/image"[^>]*?)/>', r'\1 TargetMode="External"/>', rels)
    assert linked != rels
    edit_parts(deck, lambda name, data: linked.encode("utf-8") if name == "ppt/slides/_rels/slide1.xml.rels" else data)
    keys = _keys(deck)
    assert keys[0] is None and keys[1] is not None


def test_a_link_to_a_web_address_is_not_a_picture_outside_the_file(tmp_path: Path) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two"]))
    replaced_in(deck, "ppt/slides/_rels/slide1.xml.rels", b"</Relationships>",
                b'<Relationship Id="rId9" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
                b'Target="https://example.com/" TargetMode="External"/></Relationships>')
    assert _keys(deck)[0] is not None


def test_a_page_that_is_hidden_has_another_key_from_the_same_page_shown(tmp_path: Path) -> None:
    shown = without_the_number_in(make_deck(tmp_path / "shown.pptx", ["one", "two"]))
    hidden = without_the_number_in(make_deck(tmp_path / "hidden.pptx", ["one", "two"]))
    replaced_in(hidden, page_part(1), b"<p:sld ", b'<p:sld show="0" ')
    assert _keys(shown)[0] == _keys(hidden)[0] and _keys(shown)[1] != _keys(hidden)[1]


def test_a_deck_drawn_in_another_resolution_has_other_keys(tmp_path: Path) -> None:
    deck = without_the_number_in(make_deck(tmp_path / "deck.pptx", ["one", "two"]))
    assert all(a != b for a, b in zip(_keys(deck, "200/64/r4"), _keys(deck, "300/64/r4")))
    assert all(a != b for a, b in zip(_keys(deck, "200/64/r4"), _keys(deck, "200/64/r5")))


def test_a_file_that_is_not_a_deck_has_no_keys(tmp_path: Path) -> None:
    deck = make_deck(tmp_path / "deck.pptx", ["one"])
    numbering = read_numbering(deck)
    broken = tmp_path / "broken.pptx"
    broken.write_bytes(b"not a zip")
    assert page_keys(broken, numbering, CONTEXT) is None
