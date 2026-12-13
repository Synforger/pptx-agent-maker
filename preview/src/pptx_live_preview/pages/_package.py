"""A .pptx as a zip of parts joined by relationships: read a part, and what it points to."""

from __future__ import annotations

import posixpath
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

_RELATIONSHIPS = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"


@dataclass(frozen=True)
class Relation:
    """One relationship of a part: what it is called there, what kind of thing it points to, and where."""

    id: str
    kind: str  # the last word of the relationship's type, as `slideLayout` or `image`
    target: str | None  # the name of the part it points to, or None when it points outside the file
    is_external: bool


class Package:
    """The parts of a .pptx, and the relationships between them."""

    def __init__(self, archive: zipfile.ZipFile) -> None:
        self._archive = archive
        self._names = frozenset(archive.namelist())

    @classmethod
    def open(cls, path: Path) -> Package:
        return cls(zipfile.ZipFile(path))

    def __enter__(self) -> Package:
        return self

    def __exit__(self, kind: type[BaseException] | None, reason: BaseException | None,
                 trace: TracebackType | None) -> None:
        self.close()

    def close(self) -> None:
        self._archive.close()

    def has(self, part: str) -> bool:
        return part in self._names

    def read(self, part: str) -> bytes:
        return self._archive.read(part)

    def relations(self, part: str) -> tuple[Relation, ...]:
        """What `part` points to, in the order its relationships file lists them; none when it has no such file."""
        folder, name = posixpath.split(part)
        file = posixpath.join(folder, "_rels", f"{name}.rels")
        if file not in self._names:
            return ()
        found = []
        for element in ET.fromstring(self._archive.read(file)).iter(_RELATIONSHIPS):
            target = element.get("Target", "")
            is_external = element.get("TargetMode") == "External"
            if is_external:
                resolved = None
            elif target.startswith("/"):
                resolved = target.lstrip("/")
            else:
                resolved = posixpath.normpath(posixpath.join(folder, target))
            found.append(Relation(id=element.get("Id", ""), kind=element.get("Type", "").rsplit("/", 1)[-1],
                                  target=resolved, is_external=is_external))
        return tuple(found)
