"""Which typeface names a deck uses, and which names LibreOffice already has an answer for.

Read by `render`, which gives a missing typeface the same replacement on every conversion. The deck's names come
from its theme, pages, layouts and masters; LibreOffice's answers come from its own table of replacements and the
typefaces it carries. Nothing here writes a file or starts a process.
"""

from __future__ import annotations

import functools
import re
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from html import unescape
from pathlib import Path

#: A `typeface` the run properties of a page, layout or master, or the font scheme of a theme, name for a script.
_NAMED = re.compile(r'<a:(latin|ea|cs)\b[^>]*?\btypeface="([^"]*)"')
_PART = re.compile(r"ppt/(?:theme/theme\d+|slides/slide\d+|slideLayouts/slideLayout\d+|slideMasters/slideMaster\d+)\.xml")
#: Only the font scheme of a theme names typefaces for the deck; the rest of a theme names them for its object defaults.
_FONT_SCHEME = re.compile(r"<a:fontScheme\b.*?</a:fontScheme>", re.DOTALL)
#: A name that starts with this points at the theme's typeface (= `+mj-lt`, `+mn-ea`), and is no typeface of its own.
_THEME_REFERENCE = "+"
#: The script a typeface of `a:ea` is drawn for.
EAST_ASIAN_TAG = "ea"

#: Where the registry of LibreOffice and the typefaces it carries stand in a macOS app, from the app's folder.
_REGISTRY = Path("Contents/Resources/registry/main.xcd")
_CARRIED_FONTS = Path("Contents/Resources/fonts/truetype")
_APP_FOLDERS = ("/Applications/LibreOffice.app", "~/Applications/LibreOffice.app")
_TABLE_ROW = re.compile(r'<node oor:name="([^"]+)" oor:op="replace"><prop oor:name="SubstFonts"><value>([^<]*)</value>')


@dataclass(frozen=True)
class DeckFonts:
    """The typeface names a deck uses: those a run draws East Asian text in, and those only Latin or complex text uses."""

    east_asian: frozenset[str] = frozenset()
    latin: frozenset[str] = frozenset()

    @property
    def names(self) -> frozenset[str]:
        return self.east_asian | self.latin


def deck_fonts(deck: Path) -> DeckFonts:
    """The typeface names `deck` uses; none when it cannot be read (= a broken deck is still converted)."""
    east_asian: set[str] = set()
    latin: set[str] = set()
    try:
        with zipfile.ZipFile(deck) as archive:
            for part in archive.namelist():
                if _PART.fullmatch(part):
                    _collect(archive.read(part).decode("utf-8", errors="replace"), part.startswith("ppt/theme/"),
                             east_asian, latin)
    except (OSError, zipfile.BadZipFile, KeyError, RuntimeError, NotImplementedError):
        return DeckFonts()
    return DeckFonts(frozenset(east_asian), frozenset(latin - east_asian))


def _collect(xml: str, is_theme: bool, east_asian: set[str], latin: set[str]) -> None:
    for scheme in _FONT_SCHEME.findall(xml) if is_theme else [xml]:
        for tag, typeface in _NAMED.findall(scheme):
            name = unescape(typeface).strip()
            if name and not name.startswith(_THEME_REFERENCE):
                (east_asian if tag == EAST_ASIAN_TAG else latin).add(name)


def search_name(name: str) -> str:
    """`name` as LibreOffice looks it up: lower case, letters and digits only."""
    return "".join(character for character in name.lower() if character.isalnum())


def search_names(names: Iterable[str]) -> frozenset[str]:
    return frozenset(search_name(name) for name in names)


def _app_folder(soffice: str) -> Path | None:
    candidates = [*Path(soffice).resolve().parents, *(Path(folder).expanduser() for folder in _APP_FOLDERS)]
    return next((folder for folder in candidates if (folder / _REGISTRY).is_file()), None)


@functools.cache
def libreoffice_replacements(soffice: str) -> dict[str, tuple[str, ...]]:
    """LibreOffice's own table: a name (as `search_name`) → the names it tries in turn; empty when it cannot be read."""
    folder = _app_folder(soffice)
    if folder is None:
        return {}
    text = (folder / _REGISTRY).read_text(encoding="utf-8", errors="replace")
    return {name: tuple(candidates.split(";")) for name, candidates in _TABLE_ROW.findall(text)}


@functools.cache
def libreoffice_carried(soffice: str) -> frozenset[str]:
    """The families of the typefaces the LibreOffice app carries, as `search_name`; empty when it cannot be found."""
    folder = _app_folder(soffice)
    if folder is None or not (folder / _CARRIED_FONTS).is_dir():
        return frozenset()
    return search_names(file.stem.split("-")[0] for file in (folder / _CARRIED_FONTS).iterdir())


def has_libreoffice_answer(name: str, present: frozenset[str], soffice: str) -> bool:
    """Whether LibreOffice's table lists, for `name`, a family that is `present` (as `search_name`) or that it carries.

    LibreOffice then draws `name` in that family every time. A name its table lacks, or lists only absent families
    for, is drawn in a family it picks differently in each process.
    """
    candidates = libreoffice_replacements(soffice).get(search_name(name), ())
    return any(candidate in present or candidate in libreoffice_carried(soffice) for candidate in candidates)
