"""A deck in which only some pages are kept as they are and every other page is an empty one, so that LibreOffice draws just those."""

from __future__ import annotations

import posixpath
import zipfile
from collections.abc import Collection, Sequence
from pathlib import Path

from pptx_live_preview.pages._package import Package

_SLIDE_PART = "ppt/slides/"
_LAYOUT = "slideLayout"
#: A slide with nothing on it. The layout it is on is the one the page had (a slide has to point to one), so the
#: number of masters LibreOffice makes is what it was.
_EMPTY_SLIDE = (
    b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    b'<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
    b'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
    b'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:cSld><p:spTree><p:nvGrpSpPr>'
    b'<p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/>'
    b'<a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld>'
    b'<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>')
_LAYOUT_ONLY = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/{kind}" '
    'Target="{target}"/></Relationships>')


def stub_deck(prepared: Path, parts: Sequence[str | None], keep: Collection[int], dest: Path) -> Path | None:
    """Write `prepared` to `dest` with every page but the ones at the positions in `keep` empty; None when it cannot be done.

    The pages stay where they are, so a number LibreOffice prints from the place a page stands at (a field on a
    layout or a master) is the number the whole deck would print. `parts` are the names of the slides in reading order.
    """
    stubbed = {}
    try:
        with Package.open(prepared) as package:
            for position, part in enumerate(parts):
                if part is None:
                    return None
                if position in keep:
                    continue
                layout = next((relation for relation in package.relations(part) if relation.kind == _LAYOUT), None)
                if layout is None or layout.target is None:
                    return None
                folder, name = posixpath.split(part)
                relations = posixpath.join(folder, "_rels", f"{name}.rels")
                stubbed[part] = _EMPTY_SLIDE
                stubbed[relations] = _LAYOUT_ONLY.format(
                    kind=_LAYOUT, target=posixpath.relpath(layout.target, folder)).encode("utf-8")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(prepared) as source, zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as out:
                for item in source.infolist():
                    out.writestr(item, stubbed.get(item.filename, source.read(item)))
    except (zipfile.BadZipFile, KeyError, OSError):
        return None
    return dest
