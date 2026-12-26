"""Pictures lined up, some with no name (= told without stopping a build).

並べた絵は、どれが何かを絵ごとの名前で言う (= 作法 `craft.md`)。名前と数えるのは、`caption` と `marks`、
その絵だけを持つ入れ物・カードの見出し、すぐ上か下の名前の文章。格子の頁は、同じ列の上の名前 (= 列の
見出し) も数える。並べた絵と数えるのは、枠の上端が揃う絵の 2 枚以上か、枠の左端と幅が揃う絵の 2 枚以上。

止めないのは、名前を絵の中に描いた図があるため (= 絵の中の字は測れない)。案件が
`[checks] unnamed_pictures = false` で外せる。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...layout.parts.elements import Figure, Text
from .._internal.arrangement import CLOSE, headed, holds, name_above, name_below, pictures
from .._internal.laid_pages import LaidPage, laid_pages
from ..finding import Finding

if TYPE_CHECKING:
    from ...layout.tokens import Theme
    from ...project.files.manifest import Manifest

NAME = "unnamed_pictures"
STOPS = False


def lined_up(found: list[Figure]) -> list[Figure]:
    """The pictures that stand in a row or a column with another."""
    def in_line(a: Figure, b: Figure) -> bool:
        one, two = a.frame or a.rect, b.frame or b.rect
        return (abs(one.top - two.top) <= CLOSE
                or (abs(one.left - two.left) <= CLOSE and abs(one.width - two.width) <= CLOSE))

    return [one for one in found if any(in_line(one, two) for two in found if two is not one)]


def named(page: LaidPage, picture: Figure) -> bool:
    elements = page.elements
    if any(isinstance(each, Text) and picture.where and each.where == picture.where for each in elements):
        return True
    alone = [box for box in headed(elements, picture)
             if sum(holds(box.rect, other.rect) for other in pictures(elements)) == 1]
    reach = {"within": None} if "grid" in page.data else {}
    frame = picture.frame or picture.rect
    return bool(alone) or name_above(elements, frame, **reach) or name_below(elements, picture.rect)


def run(manifest: Manifest, theme: Theme | None = None, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    findings: list[Finding] = []
    for page in laid_pages(manifest, theme):
        row = lined_up(pictures(page.elements))
        bare = [picture for picture in row if not named(page, picture)]
        if bare:
            findings.append(Finding(
                NAME, page.number, page.title,
                f"{len(bare)} of {len(row)} pictures lined up have no name "
                f"(= {', '.join(picture.source.name for picture in bare[:3])}) — write a `caption` for each"))
    return findings
