"""Build a `Theme` from a project's settings (`theme_from`), refusing what cannot be read. Read when a deck is loaded."""

from __future__ import annotations

import re
from dataclasses import fields, replace

from pptx_agent_maker.layout.geometry import cm
from pptx_agent_maker.layout.tokens._error import ThemeError
from pptx_agent_maker.layout.tokens._palette import SHADE_LOOKS, Palette
from pptx_agent_maker.layout.tokens._spacing import _furniture
from pptx_agent_maker.layout.tokens._theme import DEFAULT, Theme
from pptx_agent_maker.layout.tokens._type import BAND_LOOKS, BAND_WASHES, BAR_LOOKS, BOX_HEIGHTS, CAPTION_LOOKS, CARD_LOOKS, DERIVED, KICKERS, LEADINGS, PAPER, ROLES, SIZED, SPACED, STRONG_LINES, TABLE_LOOKS, TENTATIVE_LOOKS, Type, USES


#: 色は 6 桁の 16 進で書く (= pptx がそう持つので、途中で変換しない)
_HEX = re.compile(r"\A[0-9A-Fa-f]{6}\Z")
#: 案件が自分で決めてよいもの。これ以外はツールが持つ
_MINE = ("font", "palette", "grounds", "use", "type", "uses", "kicker", "box_height", "card_look", "bar_look", "tentative_look", "band_look", "band_wash", "shade_look", "strong_line", "caption_look", "leading",
         "table_look", "layout_of_page")


def theme_from(settings: dict | None) -> Theme:
    """The look a project sets for itself: its typeface, its colours, and how large its type is.

    ⚠ **余白と間隔を、頁や資料からは受け取らない。**頁ごとに余白が動くと、同じ役割の頁が週をまたいで
    別の形になる (= 前の世代が壊れた道)。**見た目 (= どの書体で、どの色で、どの大きさで) は案件のもの、
    頁の割り方はツールのもの**という線をここで引く。余白と間隔、字の下限を動かせるのは、案件が名前を
    付けた使い方の中だけ (= `[theme.uses]`。頁はその名前を選ぶので、同じ名前の頁は同じ形になる)。
    どう使うかは、道具が配る skill が縛る。

    文字の大きさは**資料の使い方**から決まる (= `use`。手元で読ませるか、映して話すか)。役ごとの
    上書き (= `[theme.type]`) と、案件が名前を付けた使い方 (= `[theme.uses]`) も受け取るが、大きさを
    決める所は案件のここだけ ― 資料と頁が選べるのは使い方の名前で (= `Theme.using`)、大きさそのものは
    書けない。そこが動くと、同じ役の字が頁によって違う大きさになる。

    ⚠ **知らないキーは捨てずに拒む。**綴り違いを黙って落とすと、書いた人は見た目を変えた
    つもりで、焼いた頁は既定のまま出る。
    """
    if not settings:
        return DEFAULT

    _refuse_unknown(sorted(set(settings) - set(_MINE)), "theme", _MINE)

    family = str(settings.get("font", Type().family)).strip()
    if not family:
        raise ThemeError("theme.font is empty — name a typeface, or leave the key out")

    colours = settings.get("palette") or {}
    known = tuple(f.name for f in fields(Palette) if f.name != "allowed")
    _refuse_unknown(sorted(set(colours) - set(known)), "theme.palette", known)
    for name, value in colours.items():
        if not _HEX.match(str(value)):
            raise ThemeError(
                f"theme.palette.{name} is {value!r} — a colour is six hex digits "
                'with no "#", as in "1F5FA9"'
            )

    kicker = settings.get("kicker", "above")
    if not isinstance(kicker, str) or kicker not in KICKERS:
        raise ThemeError(
            f"theme.kicker is {kicker!r} — the small words above a title stand "
            f"{' or '.join(repr(place) for place in KICKERS)} it")
    box_height = _choice(settings, "box_height", BOX_HEIGHTS, "the height of a page's boxes")
    card_look = _choice(settings, "card_look", CARD_LOOKS, "the look of a card")
    bar_look = _choice(settings, "bar_look", BAR_LOOKS, "the look of a bar of a timeline")
    tentative_look = _choice(settings, "tentative_look", TENTATIVE_LOOKS, "the look of a tentative box, bar or arrow")
    band_look = _choice(settings, "band_look", BAND_LOOKS, "the look of the bands over and under a page")
    band_wash = _band_wash(settings)
    shade_look = _choice(settings, "shade_look", SHADE_LOOKS, "the steps of a shaded cell's ground")
    strong_line = _strong_line(settings)
    caption_look = _choice(settings, "caption_look", CAPTION_LOOKS, "the look of the name under a picture")
    table_look = _choice(settings, "table_look", TABLE_LOOKS, "the look of a table")
    # 型の頁を乗せるレイアウトは、見本を読む所が使う (= `deck/_internal/under.py`)。ここは書き方だけ確かめる
    on = settings.get("layout_of_page")
    if on is not None and (isinstance(on, bool) or not isinstance(on, int) or on < 1):
        raise ThemeError(
            f"theme.layout_of_page is {on!r} — it is the number of a specimen page (= 1, 2, ...), and the "
            "declared pages sit on the layout that page sits on")

    # 使い方が自分の箱の高さと表の見た目を書いていなければ、資料の値に倣う (= 頁が名指した使い方のそれは、そこから読める)
    leading = _leading(settings, "theme")
    named = _uses(settings.get("uses"))
    scales = {name: replace(sized, box_height_set=sized.box_height_set or box_height,
                            table_look_set=sized.table_look_set or table_look,
                            leading_set=sized.leading_set or leading)
              for name, sized in {**USES, **named}.items()}
    use = settings.get("use", "read")
    if not isinstance(use, str) or use not in scales:
        raise ThemeError(
            f"theme.use is {use!r} — a deck is made to be {' or '.join(repr(name) for name in scales)} "
            "(= read at a desk, shown on a screen and spoken to, or a use named under [theme.uses])")
    # `[theme.type]` は、案件が選んだ使い方の大きさを上書きする (= ほかの使い方には掛からない。題の上の小さい字だけは
    # 名前を付けた使い方にも届く。`_kicked`)
    scales[use] = _sizes(f"a deck made to be {use}", scales[use], settings.get("type"), "theme.type")
    scales = _kicked(scales, settings.get("type"), named)
    type = replace(scales[use], family=family)
    return Theme(
        use=use,
        scales=tuple(scales.items()),
        type=type,
        palette=Palette(**{name: str(value).upper() for name, value in colours.items()}),
        spacing=_furniture(type, kicker),
        grounds=_grounds(settings.get("grounds")),
        kicker=kicker,
        box_height=type.box_height_set,
        card_look=card_look,
        bar_look=bar_look,
        tentative_look=tentative_look,
        band_look=band_look,
        band_wash=band_wash,
        shade_look=shade_look,
        strong_line_set=strong_line,
        caption_look=caption_look,
        table_look=type.table_look_set,
    )


def _choice(settings: dict, key: str, options: tuple[str, ...], what: str) -> str:
    """One of a few looks a project picks by name (= `[theme] <key>`); the first is the one left unsaid.

    ⚠ **知らない名前は拒む。**綴り違いを既定へ落とすと、書いた人は見た目を変えたつもりで、焼いた頁は
    今までのまま出る。
    """
    return _picked(settings, key, options, what, "theme") or options[0]


def _sizes(what: str, base: Type, declared, where: str, takes: tuple[str, ...] = (*SIZED, *DERIVED)) -> Type:
    """The sizes of one use, with what the project wrote for it laid over them.

    `what` は、誤りを言う時のその使い方の呼び方 (= `a deck made to be present`)、`where` は書かれた場所
    (= `theme.type`)。`takes` は、そこに書けるキー (= 誤りを言う時に並べる)。

    ⚠ **下限より小さい大きさは拒む。**下限は使い方が決める (= 映す資料は、読ませる資料より高い)。
    小さくできる口が在ると、載り切らない頁は字を縮めて通され、席から読めない頁が戻ってくる。
    下限そのものを動かせるのは、案件が名前を付けた使い方だけ (= `_uses` の `floor`)。
    """
    declared = declared or {}
    if not isinstance(declared, dict):
        raise ThemeError(f"{where} is a table of sizes in points, as in body = 14")
    _refuse_unknown(sorted(set(declared) - {*SIZED, *DERIVED}), where, takes)
    for name, value in declared.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ThemeError(f"{where}.{name} is {value!r} — a size is a number of points, as in 14")
    sized = replace(base, **{f"{name}_set" if name in DERIVED else name: value for name, value in declared.items()})
    for name in (*SIZED, *DERIVED):
        value = getattr(sized, name)
        if value < sized.minimum:
            said = f"{where}.{name} is" if name in declared else f"{where} leaves {name} at"
            raise ThemeError(
                f"{said} {value:g}pt, below the {sized.minimum:g}pt floor of {what} "
                "— nothing smaller is readable there; say less on the page instead")
    return sized


#: 使い方が大きさの役のほかに書けるキー (= 倣う先、下限、余白、資料の見た目のうち使い方ごとに選べる物)
_USE_KEYS = ("like", "floor", "spacing", "box_height", "table_look", "leading")


def _uses(declared) -> dict[str, Type]:
    """The uses a project names for itself (= `[theme.uses.<name>]`), each with its sizes.

    1 つの使い方は、道具の使い方のどれに倣うか (= `like`。必須) と、そこから変える物で書く ― 役の大きさ、
    字の下限 (= `floor`)、余白と間隔 (= `[theme.uses.<名前>.spacing]`)。書かなかった物は倣った先のまま。

    ⚠ **道具は幅を持たせ、使い方は道具が配る skill が縛る。**下限と余白を動かせる口は、ここ 1 か所 (= 名前を
    付けた使い方) にだけ在る ― 頁や資料は名前で選ぶだけなので、同じ名前の頁はどこでも同じ形になる。
    本体の箱の高さ (= `box_height`) と表の見た目 (= `table_look`) も同じ口で選べる (= 書かなければ資料の
    `[theme] box_height` と `[theme] table_look`)。

    ⚠ **道具の使い方と同じ名前は拒む。**`read` や `present` をここで書き換えられると、その大きさを決める
    口が `[theme.type]` と 2 つに割れる。
    """
    declared = declared or {}
    if not isinstance(declared, dict):
        raise ThemeError('theme.uses is a table of uses, each named: [theme.uses.detail] with like = "read"')
    found: dict[str, Type] = {}
    for name, said in declared.items():
        where = f"theme.uses.{name}"
        if name in USES:
            raise ThemeError(
                f"{where} — {name!r} is the toolkit's own use; give the project's use another name "
                "(= its sizes for the project's own `use` are written under [theme.type])")
        if not isinstance(said, dict):
            raise ThemeError(f'{where} is a table: like = "read", then the sizes it changes, as in body = 11')
        like = said.get("like")
        if not isinstance(like, str) or like not in USES:
            raise ThemeError(
                f"{where}.like is {like!r} — a use of the project's own starts from "
                f"{' or '.join(repr(use) for use in USES)}")
        base = _spaced(_floored(USES[like], said.get("floor"), where), said.get("spacing"), f"{where}.spacing")
        base = replace(base,
                       box_height_set=_picked(said, "box_height", BOX_HEIGHTS, "the height of a page's boxes", where),
                       table_look_set=_picked(said, "table_look", TABLE_LOOKS, "the look of a table", where),
                       leading_set=_leading(said, where))
        sizes = {key: value for key, value in said.items() if key not in _USE_KEYS}
        found[name] = _sizes(f"the use {name!r}", base, sizes, where, (*_USE_KEYS, *SIZED, *DERIVED))
    return found


def _kicked(scales: dict[str, Type], declared, named: dict[str, Type]) -> dict[str, Type]:
    """The uses with the deck's size of the small words of a title, in every use the project named that writes none.

    ⚠ **題の上の小さい字の大きさは、資料全体の見た目** (= 置き場の `[theme] kicker` と同じく、頁で変わらない)。
    `[theme.type]` のほかの役は案件が選んだ使い方にだけ掛かるが、この役まで同じにしていた間は、名前を付けた
    使い方の頁だけ小さい字が題の大きさに戻り、30 の使い方の全部に同じ値を写すことになった。使い方が自分で
    `kicker` を書けばそちらが勝つ。道具の使い方 (= `read` / `present` / `sheet`) には掛からない ― 案件が書いた
    大きさは案件の使い方の物で、道具の使い方を頁が選ぶのは、道具の大きさで組む時。

    受け継いだ大きさが、その使い方の下限より小さければ拒む (= 使い方に自分の `kicker` を書いてもらう)。
    """
    size = (declared or {}).get("kicker")
    if size is None:
        return scales
    kicked = dict(scales)
    for name in named:
        sized = kicked[name]
        if named[name].kicker_set is not None:
            continue
        if size < sized.minimum:
            raise ThemeError(
                f"theme.type.kicker is {size:g}pt, below the {sized.minimum:g}pt floor of the use {name!r}, which takes "
                f"it — write that use's own kicker under [theme.uses.{name}]")
        kicked[name] = replace(sized, kicker_set=size)
    return kicked


def _band_wash(said: dict) -> float:
    """How much of the accent the outlined condition band's ground takes (= `[theme] band_wash`); unsaid, the paper."""
    value = said.get("band_wash", BAND_WASHES[0])
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not BAND_WASHES[0] <= value <= BAND_WASHES[1]:
        raise ThemeError(f"theme.band_wash is {value!r} — the share of the accent mixed into the paper for the ground of "
                         f"the condition band of `band_look = \"outlined\"`, from {BAND_WASHES[0]} (= the paper) to "
                         f"{BAND_WASHES[1]} (= as deep as the conclusion band)")
    return float(value)


def _strong_line(said: dict) -> float | None:
    """How thick a strong box's line is, in points (= `[theme] strong_line`); unsaid, None (= the tool's)."""
    if "strong_line" not in said:
        return None
    value = said["strong_line"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not STRONG_LINES[0] <= value <= STRONG_LINES[1]:
        raise ThemeError(f"theme.strong_line is {value!r} — the thickness of the line of a strong box in points, "
                         f"from {STRONG_LINES[0]} to {STRONG_LINES[1]} (= unsaid, the tool's 2.25)")
    return float(value)


def _leading(said: dict, where: str) -> float | None:
    """The line height a deck or a use writes (= `leading`, a multiple of the type size); unsaid, None."""
    if "leading" not in said:
        return None
    value = said["leading"]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not LEADINGS[0] <= value <= LEADINGS[1]:
        raise ThemeError(f"{where}.leading is {value!r} — the height of a line as a multiple of the type size, "
                         f"from {LEADINGS[0]} to {LEADINGS[1]} (= 1.2 is a single line of most typefaces)")
    return float(value)


def _picked(said: dict, key: str, options: tuple[str, ...], what: str, where: str) -> str | None:
    """A look picked by name (= `[theme] <key>`, or the same key of a use); unsaid, None.

    `what` は誤りを言う時のその見た目の呼び方、`where` は書かれた場所 (= `theme`、`theme.uses.<名前>`)。
    **書いてあるのに名前でない物 (= 空、数、真偽) は、書かなかった扱いにせず拒む。**
    """
    if key not in said:
        return None
    value = said[key]
    if not isinstance(value, str) or value not in options:
        raise ThemeError(f"{where}.{key} is {value!r} — {what} is {' or '.join(repr(name) for name in options)}")
    return value


def _floored(base: Type, floor, where: str) -> Type:
    """A use with a floor of its own under its type (= `floor`, in points; unsaid, that of the use it is like)."""
    if floor is None:
        return base
    if isinstance(floor, bool) or not isinstance(floor, (int, float)) or floor <= 0:
        raise ThemeError(f"{where}.floor is {floor!r} — a floor is a size in points above zero, as in 8")
    return replace(base, minimum=floor)


def _spaced(base: Type, declared, where: str) -> Type:
    """A use with spacing of its own: everything scaled together (= `scale`), and distances set one by one in cm.

    `scale` は、手元で読ませる資料の余白と間隔の何倍か (= `TIGHTENED` に掛かる。`sheet` は 0.75)。1 つずつ書いた
    距離 (= `SPACED`) は、倍率より勝つ。
    """
    if declared is None:
        return base
    if not isinstance(declared, dict):
        raise ThemeError(f"{where} is a table: scale = 0.6, or distances in cm one by one, as in pad = 0.2")
    _refuse_unknown(sorted(set(declared) - {"scale", *SPACED}), where, ("scale", *SPACED))
    for name, value in declared.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ThemeError(f"{where}.{name} is {value!r} — a number, as in 0.2")
    scale = declared.get("scale", base.tight)
    if scale <= 0:
        raise ThemeError(f"{where}.scale is {scale:g} — how many times the spacing of a deck to be read, above zero")
    one_by_one = {name: value for name, value in declared.items() if name != "scale"}
    for name, value in one_by_one.items():
        if value < 0:
            raise ThemeError(f"{where}.{name} is {value:g}cm — a distance is zero or more")
    return replace(base, tight=scale, spaced=tuple((name, cm(value)) for name, value in one_by_one.items()))


def _grounds(declared) -> tuple[tuple[str, str], ...]:
    """The grounds a project names for what they mean (= `[theme.grounds]`), in the order written.

    ⚠ **道具の色の役と同じ名前は拒む。**`box` を宣言で上書きできると、色の役を変える口が
    `[theme.palette]` と 2 つに割れる。入れ物の白い地の名前 (= `paper`) も同じ。
    """
    if not declared:
        return ()
    if not isinstance(declared, dict):
        raise ThemeError('theme.grounds is a table of names and colours, as in "内部向け" = "EAF0F8" '
                         '(= a name in Japanese is written in quotes)')
    found = []
    for name, value in declared.items():
        name = str(name).strip()
        if not name:
            raise ThemeError("theme.grounds has a ground with no name")
        if name in ROLES:
            raise ThemeError(
                f"theme.grounds.{name} is one of the palette's own roles ({', '.join(ROLES)}) — "
                "change its colour in [theme.palette], or give this ground a name of its own")
        if name == PAPER:
            raise ThemeError(
                f"theme.grounds.{name} is the name of the white a panel may stand on (= tone = \"{PAPER}\") — "
                "give this ground a name of its own")
        if not _HEX.match(str(value)):
            raise ThemeError(
                f'theme.grounds.{name} is {value!r} — a colour is six hex digits with no "#", as in "EAF0F8"')
        found.append((name, str(value).upper()))
    return tuple(found)


def _refuse_unknown(unknown: list[str], where: str, known) -> None:
    if unknown:
        raise ThemeError(
            f"{where} does not take {', '.join(unknown)} (= it takes "
            f"{', '.join(sorted(known))}). A key nobody reads is a change that "
            "silently never happened."
        )
