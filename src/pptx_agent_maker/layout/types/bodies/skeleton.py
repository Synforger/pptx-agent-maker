"""Types made of words in boxes: `cards` (= with a picture under them if written), `board`, and `agenda`, the one type allowed to carry no picture."""

from __future__ import annotations

from ..core.read import Spec, read_tone
from ..core.registry import PageTypeError
from .compose import expansion


@expansion("cards", needs=[], takes=["figure"], figure=True, owns=["cards"])
def _cards(spec: Spec) -> dict:
    """The cards are the page (= this week's plan, what a chapter concluded), with one picture under them if `figure` is written.

    カードの行は、`card_columns` 枚ずつ (= 書かなければ全部で 1 行)。どの行も同じ高さ (= 一番高いカードの高さ。
    `match`) で、行と行の間も行の中のカードの間も使い方の `gap_m`。`figure` を書けば、札の下の残りに絵を 1 枚置く。
    書かない頁は、図の規則が拒む (= 抜け方は `figure` を足すこと)。
    """
    if spec.get("cards") is None:
        raise PageTypeError("cards: this type is the cards; give it some")
    spec.cards()                              # 札の書き方の誤りは、ここで言う (= 札は言葉とアイコンだけ。`rows` は持てない)
    cards = spec.get("cards")
    if not cards:
        raise PageTypeError("cards: the list is empty")
    columns = int(spec.get("card_columns", len(cards)))
    if columns < 1:
        raise PageTypeError("`card_columns` must be at least 1")
    rows = [{"match": "cards", "gap": "m", "above": "m", "cells": [{"card": item} for item in cards[start:start + columns]]}
            for start in range(0, len(cards), columns)]
    if spec.get("figure") is not None:
        rows.append({"above": "m", "cells": [{"figure": spec.get("figure"), "valign": "middle"}]})
    return {"rows": rows}


@expansion("board", needs=["table"], figure=True, owns=["table"])
def _board(spec: Spec) -> dict:
    """One table as the body (= the figures are the numbers), written as rows: an empty row, then the table.

    表は図解に数えない。毎週積み上げる早見表のような頁も、絵かグラフと並べて組む
    (= `figure`・`chart` の頁に表を添える、`compose` のマスに絵かグラフと並べる)。最初の空の段は高さを取らず、
    表の上に使い方の `gap_m` を置く (= 本体の下に続く表と同じ位置)。
    """
    table = {"table": spec.get("table")}
    if "table_columns" in spec.data:
        table["table_columns"] = spec.get("table_columns")
    return {"rows": [{"cells": [{"text": ""}]}, {"above": "m", "cells": [table]}]}


#: 章の番号の出し方 (= `numbers`)。丸の数字は字として在るのが 20 まで
NUMBERS = ("plain", "circled")
_CIRCLED = 0x2460


def _numbered(spec: Spec, count: int):
    """How a chapter's number is written in front of its name (= `1.` unless the page asks for circles)."""
    numbers = spec.get("numbers", "plain")
    if not isinstance(numbers, str) or numbers not in NUMBERS:
        raise PageTypeError(
            f"agenda: `numbers` is {numbers!r} — chapters are numbered {' or '.join(repr(n) for n in NUMBERS)}")
    if numbers == "circled" and count > 20:
        raise PageTypeError(
            f"agenda: {count} chapters cannot be numbered in circles — the circled numbers stop at 20")
    return (lambda number: chr(_CIRCLED + number - 1)) if numbers == "circled" else (lambda number: f"{number}.")


#: 目次の描き方 (= `look`)。`boxes` は字の高さの箱、`cards` は右の列を章の数で等分した角丸のカードに、
#: 番号を塗りの丸で置く (= 案件の資料で使ってきた目次の形)
LOOKS = ("boxes", "cards")
#: `cards` の右の列の見出し
CARDS_HEADING = "アジェンダ"
#: 章の名前と要旨を分ける記号 (= `名前 ― 要旨` は、名前を太字の 1 行目、要旨を細字の 2 行目にする)
SUMMARY = " ― "


#: `cards` の左の列と右の列の幅の比 (= 案件の資料の目次は、 一覧の側が少し広い)
CARDS_COLUMNS = (11, 10)
#: 左の一覧の章の印 (= 章の字と同じ色) と小項目の印 (= 字は本文の色、 印だけ灰)。 どちらも字とは別の箱に置く
#: (= 印を字と同じ run に入れると、 頁を複製して章の名前を差し替える時に、 印付きの文言を別に書くことになる)
CHAPTER_MARK, ITEM_MARK = "\u2022", "\u2013"
#: 左の一覧の印の出し方 (= `list_marks`)。`marks` は上の 2 つの印、`numbers` は章を「1」、小項目を章ごとに「(1)」と
#: 番号で置き、下の段には印を置かない (= 下の段は頁の名前で、頁の名前が自分の番号を持つ)
LIST_MARKS = ("marks", "numbers")


#: 章の中身 1 つ (= 小項目の名前と、 その下に並べる名前。 下の段を書かない小項目は空の並び)
Item = tuple[str, list[str]]
#: 章 1 つ (= 章の名前と、 その小項目)
Chapter = tuple[str, list[Item]]


def _read_buckets(raw: list, here: frozenset[int]) -> list[Chapter]:
    """The chapters `buckets` writes, each item with the names under it, folded to the chapter in hand.

    小項目は名前か `["名前", ["下の段", …]]` (= 章 → 小項目 → 下の段の 3 段)。 下の段を出すのは `highlight` が
    名指した章 (= 並べれば並べた全部) だけで、 章を名指さない目次は全部の章で出す (= 進行型の目次では、 ほかの
    章は小項目までで章の形が読める。 全部の章の下の段を並べると、 一覧が頁に入らない)。
    """
    chapters: list[Chapter] = []
    for number, (title, items) in enumerate(raw, start=1):
        read: list[Item] = []
        for item in items:
            if not isinstance(item, (list, tuple)):
                read.append((str(item), []))
                continue
            if (len(item) != 2 or isinstance(item[0], (list, tuple)) or not isinstance(item[1], (list, tuple))
                    or any(isinstance(name, (list, tuple)) for name in item[1])):
                raise PageTypeError(
                    f"agenda: an item of chapter {number} is {item!r} — an item is a name, or "
                    "[name, [the names under it]], and the names under it hold nothing under them")
            read.append((str(item[0]), [str(name) for name in item[1]] if not here or number in here else []))
        chapters.append((str(title), read))
    return chapters


def _highlighted(spec: Spec, count: int) -> frozenset[int]:
    """The chapters `highlight` names: one number, or a list of them.

    並べるのは、 次の目次までに話す章を全部光らせる時 (= 2 章の前に目次を挟まない資料の頭の目次で、 1 章と 2 章)。
    """
    said = spec.get("highlight", 0)
    if isinstance(said, (list, tuple)):
        if not said or any(isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= count for n in said):
            raise PageTypeError(
                f"agenda: `highlight` is {said!r} — a chapter's number, or a list of them, each 1 to {count}")
        return frozenset(said)
    here = int(said)
    if here and not 1 <= here <= count:
        raise PageTypeError(f"agenda: `highlight` is {here}, but there are {count} buckets")
    return frozenset({here}) if here else frozenset()


def _list_only(spec: Spec, look: str, count: int) -> frozenset[int]:
    """The chapters `list_only` keeps to the list on the left (= no card on the right)."""
    numbers = spec.get("list_only")
    if numbers is None:
        return frozenset()
    if look != "cards":
        raise PageTypeError("agenda: `list_only` keeps a chapter off the cards `look = \"cards\"` draws")
    if (not isinstance(numbers, (list, tuple))
            or any(isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= count for n in numbers)):
        raise PageTypeError(
            f"agenda: `list_only` is {numbers!r} — a list of the numbers of chapters (= [4]), each 1 to {count}")
    if len(set(numbers)) == count:
        raise PageTypeError("agenda: `list_only` names every chapter — the cards need one chapter at least")
    return frozenset(numbers)


@expansion("agenda", needs=["buckets"],
           takes=["highlight", "highlight_tone", "numbers", "look", "highlight_item", "list_marks", "list_only",
                  "appendix"],
           figure=False)  # 図解なしで通るのは目次だけ
def _agenda(spec: Spec) -> dict:
    """Every item on the left, the buckets on the right, this chapter marked.

    進行型の目次 (= 章の頭ごとに 1 枚置き、その章だけを強調する)。⚠ **実頁の無い
    小項目を書かない** ― 目次に残すと翌週がそれを輸入して持ち越す。

    小項目は `["名前", ["下の段", …]]` と書けば、その下にもう 1 段並ぶ (= 章 → 中の段 → 頁の名前)。下の段が
    出るのは `highlight` の章だけ (= 章を名指さない目次は全部の章)。

    強調は、書かなければ章の名前の下の言葉 (= `◀ この章`)。`highlight_tone` を書けば、その章の箱が
    その地になり、言葉は置かない (= 地が言っていることを、もう 1 度言葉で言わない)。`look = "cards"` では、
    今の章のカードの地と丸と題がその色の役になる (= 書かなければ差し色)。`numbers = "circled"`
    は章の番号を丸の数字で書く。`look = "cards"` の `list_marks = "numbers"` は、左の一覧の印を番号にする。
    `look = "cards"` の `list_only = [4]` は、その章を左の一覧にだけ出し、右のカードに出さない (= 付録)。
    `appendix = true` は付録の頭の目次で、中身は manifest を読む所が埋める (= `deck/sections.py`、`with_appendix`)。
    `highlight = [1, 2]` は並べた章を全部今の章と同じに強調する (= 次の目次までに話す章を全部光らせる)。
    `highlight_item` は章を 1 つ名指した時だけ書け、`highlight_tone` は名指した章のうちカードのある章に付く。

    組み方は `compose` の段 1 つ (= 本体の全高を使う)。左のマスが一覧 (= `look = "cards"` は部品 `outline`、`boxes` は
    `points`)、右のマスが章の段で、段が残りの高さを章の数で分ける。

    ⚠ **一覧も章の箱も、自分の言葉ぶんの高さが取れなければ止まる。**取れる高さに切り詰めて置いて
    いた間は、箱の中の字が箱の下の線に乗った (= 狭いマスに入れた目次で、焼いて出た)。
    """
    if not isinstance(spec.get("appendix", False), bool):
        raise PageTypeError(f"agenda: `appendix` is {spec.get('appendix')!r} — true, on the agenda that opens the appendix")
    raw = spec.get("buckets")
    if not raw:
        raise PageTypeError("agenda: `buckets` is empty — an agenda with no chapters")
    here = _highlighted(spec, len(raw))
    buckets = _read_buckets(raw, here)
    look = spec.get("look", "boxes")
    if not isinstance(look, str) or look not in LOOKS:
        raise PageTypeError(f"agenda: `look` is {look!r} — an agenda is drawn as {' or '.join(map(repr, LOOKS))}")
    item = spec.get("highlight_item")
    if item is not None:
        if look != "cards":
            raise PageTypeError("agenda: `highlight_item` marks an item of the list `look = \"cards\"` draws")
        if len(here) > 1:
            raise PageTypeError(
                f"agenda: `highlight_item` marks an item of one chapter, and `highlight` names {sorted(here)}")
        if (not here or isinstance(item, bool) or not isinstance(item, int)
                or not 1 <= item <= len(buckets[min(here) - 1][1])):
            raise PageTypeError(
                f"agenda: `highlight_item` is {item!r} — the number of an item of the chapter `highlight` names")
    marks = spec.get("list_marks")
    if marks is not None:
        if look != "cards":
            raise PageTypeError("agenda: `list_marks` sets the marks of the list `look = \"cards\"` draws")
        if not isinstance(marks, str) or marks not in LIST_MARKS:
            raise PageTypeError(
                f"agenda: `list_marks` is {marks!r} — the list is marked {' or '.join(map(repr, LIST_MARKS))}")
    listed = _list_only(spec, look, len(buckets))
    ground = spec.get("highlight_tone")
    if ground is not None:
        if not here:
            raise PageTypeError(
                "agenda: `highlight_tone` is the ground of the chapter `highlight` names, and no chapter is named")
        if here <= listed:
            raise PageTypeError(
                f"agenda: `highlight_tone` is the ground of a card, and every chapter `highlight` names "
                f"({', '.join(map(str, sorted(here)))}) is in `list_only` — none has a card; the list marks it in the accent")
        read_tone(spec, {"tone": ground}, "agenda: `highlight_tone`", "box")
    if look == "cards":
        if spec.get("numbers") is not None:
            raise PageTypeError("agenda: `numbers` is for the boxes; the cards number their chapters in discs")
        return {"rows": [_cards_row(buckets, here, item or 0, marks == "numbers", ground, listed)]}
    return {"rows": [_boxes_row(buckets, here, _numbered(spec, len(buckets)), ground)]}


def _cards_row(buckets: list[Chapter], here: frozenset[int], item: int, numbered: bool, ground: str | None,
               listed: frozenset[int]) -> dict:
    """The agenda `look = "cards"` as one row: an `outline` of every chapter on the left, a heading and one numbered card per chapter on the right.

    左の一覧は章を `•` で章の大きさの字に、小項目を一段下げた `–` で本文の字に、小項目の下の段をもう一段下げた `–` で
    本文の字にし、今の章だけ差し色の太字にする (= `highlight_item` は今の章の小項目を 1 つ差し色の太字にする。
    章の途中から入り直す頁のため)。`here` に章が並べば、並んだ章を全部今の章と同じに描く。小項目と下の段の印だけ灰。
    右のカードは列の高さを章の数で等分する。`numbered` (= `list_marks = "numbers"`) は左の一覧の印を番号にする
    (= 章は右のカードの丸と同じ数、小項目は章ごとに「(1)」から、下の段は印なし)。`listed` (= `list_only`) の章は
    左の一覧にだけ出し、右のカードは残りの章で列を等分する (= 丸の数は章の番号のまま)。
    """
    lines: list[dict] = []
    cards: list[dict] = []
    for number, (title, items) in enumerate(buckets, start=1):
        marked = number in here
        name, _, summary = title.partition(SUMMARY)
        lines.append({"text": name, "bullet": str(number) if numbered else CHAPTER_MARK, "size": "stage",
                      "tone": "accent" if marked else "ink", "bold": marked, "above": "s"})
        for index, (entry, under) in enumerate(items, start=1):
            picked = marked and index == item
            lines.append({"text": entry, "bullet": f"({index})" if numbered else ITEM_MARK, "indent": 1,
                          "tone": "accent" if picked else "ink", "bullet_tone": "accent" if picked else "muted",
                          "bold": picked})
            lines.extend({"text": each, "bullet": "" if numbered else ITEM_MARK, "indent": 2, "bullet_tone": "muted"}
                         for each in under)
        if number not in listed:
            card = {"number": number, "name": name, **({"summary": summary} if summary else {})}
            if marked:
                card = {**card, "marked": True, **({"tone": ground} if ground else {})}
            cards.append({"above": "m" if not cards else "s", "weight": 1, "cells": [{"numbered": card}]})
    heading = {"cells": [{"text": CARDS_HEADING, "role": "label"}]}
    left, right = CARDS_COLUMNS
    return {"gap": "l", "cells": [{"outline": lines, "weight": left}, {"rows": [heading, *cards], "weight": right}]}


def _boxes_row(buckets: list[Chapter], here: frozenset[int], number_of, ground: str | None) -> dict:
    """The agenda `look = "boxes"` as one row: every chapter and item as lines on the left, one box per chapter on the right.

    章の箱は、今の章だけ地 (= `highlight_tone`) か言葉 (= `◀ この章`) で示す。箱は自分の高さで上に寄り、頁の高さを使う
    資料では列の等分を使い切る。
    """
    lines: list[str] = []
    boxes: list[dict] = []
    for number, (title, items) in enumerate(buckets, start=1):
        lines.append(title)
        for entry, under in items:
            lines.append(f"    {entry}")
            lines.extend(f"        {name}" for name in under)
        marked = number in here
        card = {"heading": f"{number_of(number)} {title}"}
        if marked and ground is None:
            card["body"] = "◀ この章"
        if marked and ground is not None:
            card["tone"] = ground
        boxes.append({**({"above": "m"} if boxes else {}), "weight": 1, "cells": [{"card": card}]})
    return {"gap": "l", "cells": [{"points": lines, "weight": 1}, {"rows": boxes, "weight": 1}]}
