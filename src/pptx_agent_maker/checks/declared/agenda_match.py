"""An agenda and the pages that do not say the same thing (= told without stopping a build).

言うのは 3 つ ― どの目次の頁でも強調されない章 (= 章の変わり目に目次が無い)、強調の順が章の順と逆の目次、
`kicker` の章と節の番号 (= `3-2` の形) と目次の小項目の食い違い (= 目次に無い番号と、頁の無い小項目)。
長い章の中の目次は検査 `section_agenda` が言うので、ここは言わない。

節の番号は、目次の小項目が番号を書いていればその番号、書いていなければ小項目の並びの位置と突き合わせる。
`kicker = "auto"` が振る形 (= `3-2 | 章の名前`) の後ろの番号は、章の中の頁の数なので見ない。強調されない章は、
資料が 2 つ以上の章を強調するか、その章の番号を `kicker` に持つ頁が在る時だけ言う (= 章を 1 つだけ扱う資料は
言わない)。強調する目次が 1 枚も無い資料と、目次ごとに章の名前が違う資料は、章を追わない。複製と輸入の頁が
ある資料では、頁の無い小項目は言わない (= その頁の札は読めない)。章を全部強調する目次 (= まとめ) は、順に
数えない。

止めないのは、資料が章の一部だけを扱うことがあるため。章と節の中身が合っているかは測れない。案件が
`[checks] agenda_match = false` で外せる。
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ...layout.types.bodies.skeleton import SUMMARY
from ..finding import Finding

if TYPE_CHECKING:
    from ...layout.tokens import Theme
    from ...project.files.manifest import Manifest

NAME = "agenda_match"
STOPS = False

#: 章と節の番号で始まる文 (= `3-2`)。日付のような後ろに続く数は読まない
_SECTION = re.compile(r"^\s*(\d{1,2})\s*[-‐‑–−－]\s*(\d{1,2})(?![\d\-‐‑–−－])")


def _section(words: object) -> tuple[int, int] | None:
    found = _SECTION.match(str(words))
    return (int(found.group(1)), int(found.group(2))) if found else None


def _short(name: object) -> str:
    return str(name).split(SUMMARY, 1)[0].strip()


def _chapters(buckets: object) -> list[tuple[str, list[str]]]:
    """(its short name, the names of its items) of each chapter (= an agenda whose shape the type refuses gives none)."""
    found = []
    for chapter in buckets if isinstance(buckets, list) else []:
        if not (isinstance(chapter, (list, tuple)) and len(chapter) == 2 and isinstance(chapter[1], list)):
            return []
        items = [str(item[0] if isinstance(item, (list, tuple)) else item) for item in chapter[1]]
        found.append((_short(chapter[0]), items))
    return found


def _marked(data: dict, count: int) -> list[int]:
    said = data.get("highlight")
    said = said if isinstance(said, (list, tuple)) else [said]
    return [each for each in said if isinstance(each, int) and not isinstance(each, bool) and 1 <= each <= count]


def _numbered_pages(manifest: Manifest, chapters: list) -> list[tuple[int, int, int, bool]]:
    """(page, chapter, section, whether the section number counts pages) of each kicker that starts with numbers."""
    found = []
    for number, entry in enumerate(manifest.entries, start=1):
        kicker = str(entry.data.get("kicker", "")) if entry.kind == "declare" else ""
        said = _section(kicker)
        if said is None:
            continue
        name, separator, after = _SECTION.sub("", kicker, count=1).replace("｜", "|").partition("|")
        chapter, section = said
        counts = (bool(separator) and not name.strip() and 1 <= chapter <= len(chapters)
                  and after.strip() == chapters[chapter - 1][0])
        found.append((number, chapter, section, counts))
    return found


def run(manifest: Manifest, theme: Theme | None = None, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    agendas = [(number, entry.data) for number, entry in enumerate(manifest.entries, start=1)
               if entry.kind == "declare" and entry.data.get("type") == "agenda"]
    listed = [_chapters(data.get("buckets")) for _number, data in agendas]
    if not agendas or not listed[0]:
        return []
    chapters = listed[0]
    if any([name for name, _items in other] != [name for name, _items in chapters] for other in listed):
        return []
    said: dict[int, list[str]] = {}

    marks = [(number, _marked(data, len(chapters)), data) for number, data in agendas]
    marked = {chapter for _number, here, _data in marks for chapter in here}
    aside = {chapter for _number, data in agendas for chapter in data.get("list_only") or []}
    pages = _numbered_pages(manifest, chapters)
    # 章を 1 つだけ扱う資料 (= 週の報告) を外す ― 章を追う資料か、その章の番号の頁が在る時だけ言う
    walked = {chapter for _number, here, data in marks if not data.get("appendix") for chapter in here}
    numbered = {chapter for _number, chapter, _part, _counts in pages}
    missing = [chapter for chapter in range(1, len(chapters) + 1)
               if chapter not in marked | aside and (len(walked) > 1 or chapter in numbered)]
    if marked and missing:
        said.setdefault(agendas[0][0], []).append(
            f"no agenda highlights chapter {', '.join(str(chapter) for chapter in missing)} — put an agenda where "
            "that chapter begins")
    before: list[int] = []
    for number, here, data in marks:
        if not here or len(here) == len(chapters) > 1 or data.get("appendix"):
            continue
        if before and min(here) < min(before):
            said.setdefault(number, []).append(f"highlights chapter {min(here)} after chapter {min(before)} — "
                                               "the agendas run against the order of the chapters")
        before = here

    written = {numbers for _name, items in chapters for item in items if (numbers := _section(item))}
    for number, chapter, section, counts in pages:
        items = chapters[chapter - 1][1] if 1 <= chapter <= len(chapters) else None
        if written and not counts:
            absent = (chapter, section) not in written
        else:
            absent = items is None or (not counts and bool(items) and section > len(items))
        if absent:
            said.setdefault(number, []).append(f"its kicker says {chapter}-{section}, and no agenda lists that")

    first = agendas[0][0]
    if all(entry.kind == "declare" for entry in manifest.entries[first:]):
        for chapter, (_name, items) in enumerate(chapters, start=1):
            here = {section for _number, at, section, counts in pages if at == chapter and not counts}
            if not here:
                continue
            wanted = sorted(section for at, section in written if at == chapter) if written else range(1, len(items) + 1)
            empty = [f"{chapter}-{section}" for section in wanted if section not in here]
            if empty:
                said.setdefault(first, []).append(f"no page has the kicker {', '.join(empty)} of an item listed here")

    titles = {number: str(entry.data.get("title", ""))[:60] for number, entry in enumerate(manifest.entries, start=1)}
    return [Finding(NAME, number, titles[number], "; ".join(whys)) for number, whys in sorted(said.items())]
