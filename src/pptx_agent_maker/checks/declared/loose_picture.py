"""A picture that fills less than 6 tenths of the frame it is given (= told without stopping a build).

絵は縦横比を保って枠に置かれるので、枠と比の違う絵は、横か縦が空く。枠は `task frames` が出す物と同じ
(= マスいっぱいから、名の行を除いた所)。直し方は、枠の比で描き直すか、配置を変えること。

止めないのは、写真のように描き直せない絵と、空きを残して置きたい絵があるため。表のセルと線表の棒の中の絵と
アイコンは見ない。測るのは絵の外形だけで、絵の中の白い余白は測れない。案件が `[checks] loose_picture = false` で外せる。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .._internal.arrangement import pictures
from .._internal.laid_pages import laid_pages
from ..finding import Finding

if TYPE_CHECKING:
    from ...layout.tokens import Theme
    from ...project.files.manifest import Manifest

NAME = "loose_picture"
STOPS = False
#: 絵が使うはずの、枠の面積の割合
FILLED = 0.6


def run(manifest: Manifest, theme: Theme | None = None, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    findings: list[Finding] = []
    for page in laid_pages(manifest, theme):
        loose = []
        for picture in pictures(page.elements):
            frame = picture.frame
            if frame is None or frame.width <= 0 or frame.height <= 0:
                continue
            share = picture.rect.width * picture.rect.height / (frame.width * frame.height)
            if share < FILLED:
                loose.append(f"{picture.source.name} ({round(share * 100)}%)")
        if loose:
            findings.append(Finding(
                NAME, page.number, page.title,
                f"{', '.join(loose)} of the frame is all a picture fills — draw it in the frame's shape "
                "(`task frames`), or change the layout"))
    return findings
