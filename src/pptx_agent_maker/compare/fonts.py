"""Which typefaces a deck names, and which of them this machine does not have.

`pptx-agent-maker compare` asks this before it prints, so a person is told when the pages it counted were drawn
in stand-in faces. Reads the decks and starts `fc-match`; the judging is `font_match.py`.

A run that points at the theme's face (`+mn-lt` and the like) is resolved with `deck._internal.look.look_of`, the
reader the toolkit already keeps for a deck's look. It is borrowed from the inside of `deck` rather than made public
there, so that the public surface of `deck` stays the building of decks.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import zipfile
from collections.abc import Iterable
from pathlib import Path

from ..deck._internal.look import look_of
from .font_match import is_installed

_SLIDE_PART = re.compile(r"ppt/slides/slide\d+\.xml")
_NAMED = re.compile(rb'<a:(?:latin|ea) typeface="([^"]*)"')
_THEME_REFERENCE = "+"


def fonts_named(deck: Path) -> set[str]:
    """The typefaces the runs of a deck's pages name (= `a:latin` and `a:ea`).

    ⚠ **見るのは頁の字が名指した書体で、テーマの書体ではない。**`[theme] font` を宣言した資料はテーマに
    元の書体を残したまま、頁の字に宣言した書体を書く (= 実測: テーマは Meiryo、字 20 件は Hiragino Sans)。
    テーマを読むと、使っていない書体を知らせ、使っている書体を見落とす。字がテーマを指す書体 (= `+mn-lt` など)
    だけ、テーマの書体 (= `look_of`、道具が見本から読むのと同じ所) に置き換える。書体を名指さない字は
    数えない (= 道具が組む頁の字は全部名指している)。
    """
    named: set[str] = set()
    with zipfile.ZipFile(deck) as archive:
        for part in archive.namelist():
            if _SLIDE_PART.fullmatch(part):
                named.update(face.decode("utf-8") for face in _NAMED.findall(archive.read(part)))
    named.discard("")
    references = {face for face in named if face.startswith(_THEME_REFERENCE)}
    if references:
        named -= references
        theme_face = look_of(deck).get("font")
        if theme_face:
            named.add(theme_face)
    return named


def missing_fonts(faces: Iterable[str]) -> list[str] | None:
    """The typefaces among `faces` this machine does not have, in name order; None when `fc-match` is not here.

    ⚠ **The preview draws a missing typeface in the same one every time**: those `render.FONT_SUBSTITUTES` lists
    (= Meiryo, Yu Gothic, the MS families) in the family it names, and any other name a deck uses in Hiragino
    (= a name an East Asian run uses) or Arial, unless LibreOffice has an answer of its own. This looks at what
    fontconfig has, which need not be the list LibreOffice finds for itself (= the notice is a guide).
    """
    faces = sorted(set(faces))
    if not faces:
        return []
    fc_match = shutil.which("fc-match")
    if fc_match is None:
        return None
    missing = []
    for face in faces:
        done = subprocess.run([fc_match, "-f", "%{family}", face], capture_output=True, text=True)
        if done.returncode == 0 and not is_installed(face, done.stdout.split(",")):
            missing.append(face)
    return missing
