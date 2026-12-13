"""Decks for the tests of drawing only the pages that changed: made with python-pptx, and edited part by part."""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.util import Inches, Pt

#: A typeface every machine has, so that what is drawn is the same each time.
TYPEFACE = "Arial"
_FIELD = ('<a:fld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
          'id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}" type="KIND"><a:rPr lang="en-US" sz="1800"><a:latin typeface="Arial"/></a:rPr>'
          "<a:t>TEXT</a:t></a:fld>")
_BOX = ('<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:nvSpPr><p:cNvPr id="99" name="Field"/>'
        '<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="457200" y="5600000"/>'
        '<a:ext cx="2000000" cy="400000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
        "<p:txBody><a:bodyPr/><a:p>FIELD</a:p></p:txBody></p:sp>")


def picture(color: str) -> bytes:
    """A small PNG of one colour."""
    out = io.BytesIO()
    Image.new("RGB", (40, 40), color).save(out, "PNG")
    return out.getvalue()


def make_deck(path: Path, texts: Sequence[str], *, pictures: Mapping[int, bytes] | None = None) -> Path:
    """A deck with one page for each of `texts` (blank layout), and a picture on the pages `pictures` names."""
    prs = Presentation()
    for position, text in enumerate(texts):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        run = slide.shapes.add_textbox(Inches(0.5), Inches(0.4), Inches(8), Inches(1)).text_frame.paragraphs[0].add_run()
        run.text, run.font.name, run.font.size = text, TYPEFACE, Pt(28)
        if pictures and position in pictures:
            slide.shapes.add_picture(io.BytesIO(pictures[position]), Inches(1), Inches(2), Inches(2))
    prs.save(path)
    return path


def edit_parts(path: Path, edit: Callable[[str, bytes], bytes]) -> Path:
    """Write `path` again with each part as `edit(name, bytes)` answers."""
    with zipfile.ZipFile(path) as source:
        parts = [(item, edit(item.filename, source.read(item))) for item in source.infolist()]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
        for item, data in parts:
            out.writestr(item, data)
    return path


def with_field_box(path: Path, part: str, kind: str, text: str = "1") -> Path:
    """Put a text box that holds a field of type `kind` on `part` (a slide, a layout or the master), outside a placeholder."""
    field = _FIELD.replace("KIND", kind).replace("TEXT", text)
    box = _BOX.replace("FIELD", field).encode("utf-8")
    return edit_parts(path, lambda name, data: data.replace(b"</p:spTree>", box + b"</p:spTree>", 1) if name == part else data)


def page_part(position: int) -> str:
    """The name of the part of the page at `position` of a deck `make_deck` made (= they are named in the order made)."""
    return f"ppt/slides/slide{position + 1}.xml"


MASTER = "ppt/slideMasters/slideMaster1.xml"
LAYOUT = "ppt/slideLayouts/slideLayout7.xml"  # the blank layout of the default template


def replaced_in(path: Path, part: str, old: bytes, new: bytes) -> Path:
    """Write `path` again with `old` replaced by `new` in `part` (and fail if `old` is not there)."""
    seen = []

    def edit(name: str, data: bytes) -> bytes:
        if name != part:
            return data
        seen.append(True)
        assert old in data, f"{old!r} is not in {part}"
        return data.replace(old, new)

    edit_parts(path, edit)
    assert seen, f"{part} is not in the deck"
    return path


def without_the_number_in(path: Path) -> Path:
    """The deck with the number fields of its master and layouts turned into another kind of field, so that no page prints a number."""
    return edit_parts(path, lambda name, data: re.sub(rb'type="slidenum"', b'type="other"', data)
                      if name.startswith(("ppt/slideMasters/", "ppt/slideLayouts/")) else data)
