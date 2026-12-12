"""How far each character moves a line along, and the typefaces the table is measured for. Read by `advance` and the page builders."""

from __future__ import annotations


#: 1 文字が横に取る幅 (= 級数に対する比)。**字によって 3 倍違う**ので、一律の比で数えると
#: `i` の多い語は余り、`m` の多い語は溢れる。値は書体の file が持つ送り幅を測ったもので
#: (= `scripts/generate/measure-advance.py` が出す。0.02 刻みで切り上げ)、書体の系統ごとに 1 枚持つ。
#: `any` は測っていない書体が引く表で、幅の広い書体 (= Verdana / Meiryo) に合わせてある ―
#: 知らない書体では溢れない側へ外し、狭い書体では少し余る。全角は 1。
_ADVANCE = {
    "any": {
        0.28: "'il",
        0.36: " fj",
        0.38: ",.",
        0.40: "!t",
        0.44: "Ir",
        0.46: "\"()-/:;J[]|",
        0.54: "csz",
        0.56: "?L",
        0.58: "F",
        0.60: "ekvxy",
        0.62: "Pao",
        0.64: "$*0123456789ETY\\_`bdghnpqu{}",
        0.70: "ABCKRSVXZ",
        0.74: "&U",
        0.76: "HN",
        0.78: "DG",
        0.80: "OQ",
        0.82: "#+<=>^~",
        0.84: "w",
        0.86: "M",
        0.98: "m",
        1.02: "@W",
        1.08: "%",
    },
    "arial": {
        0.20: "'",
        0.24: "ijl",
        0.26: "|",
        0.28: " !,./:;I[\\]ft",
        0.34: "()-`r{}",
        0.36: "\"",
        0.40: "*",
        0.48: "^",
        0.50: "Jcksvxyz",
        0.56: "#$0123456789?L_abdeghnopqu",
        0.60: "+<=>~",
        0.62: "FTZ",
        0.68: "&ABEKPSVXY",
        0.74: "CDHNRUw",
        0.78: "GOQ",
        0.84: "Mm",
        0.90: "%",
        0.96: "W",
        1.02: "@",
    },
}
#: 太字の 1 文字の幅 (= 書体の太字の file を、細字と同じ道具で測った物)。太字は字によって広がり方が違い、Arial の
#: 数字のように細字と同じ幅の字もある ― 小文字の平均の倍率を一律に掛けていた間は、数字と大文字の多い太字の見出しが
#: 描くと 1 行に収まるのに 2 行と数えられ、同じ段のカードと見出しの高さがずれた
_ADVANCE_BOLD = {
    "any": {
        0.34: "'",
        0.36: " il",
        0.38: ",.",
        0.42: "!:;j",
        0.44: "f",
        0.46: "t",
        0.48: "-",
        0.50: "r",
        0.56: "()IJ[]|",
        0.60: "\"csz",
        0.62: "?",
        0.64: "L",
        0.66: "Fvy",
        0.68: "aekx",
        0.70: "/ETZ\\bdgopq",
        0.72: "$*0123456789S_`hnu{}",
        0.74: "CPY",
        0.78: "ABKVX",
        0.80: "R",
        0.82: "GU",
        0.84: "DH",
        0.86: "NOQ",
        0.88: "#&+<=>^~",
        0.96: "M",
        0.98: "w",
        1.02: "@",
        1.06: "m",
        1.14: "W",
        1.28: "%",
    },
    "arial": {
        0.24: "'",
        0.28: " ,./I\\ijl|",
        0.34: "!()-:;[]`ft",
        0.40: "*r{}",
        0.48: "\"",
        0.50: "z",
        0.56: "#$0123456789J_aceksvxy",
        0.60: "+<=>^~",
        0.62: "?FLTZbdghnopqu",
        0.68: "EPSVXY",
        0.74: "&ABCDHKNRU",
        0.78: "GOQw",
        0.84: "M",
        0.90: "%m",
        0.96: "W",
        0.98: "@",
    },
}
_ADVANCE_OF = {group: {character: wide for wide, characters in table.items() for character in characters}
               for group, table in _ADVANCE.items()}
_ADVANCE_BOLD_OF = {group: {character: wide for wide, characters in table.items() for character in characters}
                    for group, table in _ADVANCE_BOLD.items()}
#: 等幅の書体は、半角が全部同じ幅 (= Consolas は 1 em の 1126/2048。PowerPoint の Mac 版に入っている 4 書体の
#: 字幅の表を読んで確かめた。太字も同じ幅)
_ADVANCE_OF["mono"] = _ADVANCE_BOLD_OF["mono"] = {chr(code): 1126 / 2048 for code in range(0x20, 0x7F)}
#: 表のセルの状態の印 (= ○◔◑◕● と ✓△×) を置く書体。**印の字形を全部持つ書体は限られる** ―
#: 書体の file を読んで確かめたところ、Meiryo は 8 つとも持ち、Arial・Calibri・游ゴシックは 4 分の 1 と
#: 4 分の 3 の円、✓ を持たない。案件の書体が何であっても、印だけはこの書体で置く (= 字のまま置けるので、
#: 人が PowerPoint で直せる)
MARK_FACE = "Meiryo"
#: コード・コマンド・数式の行を置く等幅の書体 (= `compose` の文章の `role = "mono"`)。Windows と、PowerPoint の
#: Mac 版 (= app の中の書体) の両方に在る。案件の書体が何であっても、等幅の行だけはこの書体で置く (= 桁が揃わないコードは読めない)
MONO_FACE = "Consolas"
#: どの書体がどの表を引くか (= 名前の頭で引く)。Helvetica は Arial と同じ字幅に作られている
_FAMILY = {"arial": "arial", "helvetica": "arial", "consolas": "mono"}
#: 表に無い半角 (= アクセント付きの字など) はこの幅で数える
_ADVANCE_OTHER = 0.7
#: 日本語の書体が 1 字を 1 em の幅で組む記号の範囲 (= ■ ● → ※ — … ① ─ ★ ♪ ✓ など。全角ではない符号位置に在るので、
#: 数えないと `_ADVANCE_OTHER` の 0.7 になり、札の頭に ■ を付けた 3 字の札が「入る」と数えられて折れた)。
#: `scripts/generate/measure-advance.py` が `any` の書体から出す (= 細字か太字のどちらかが 0.98 em 以上の字)。
#: Arial の組も同じに数える (= 記号は測っていない。狭く外すより、広い側へ外す)。等幅の書体は記号を自分の字形で
#: 持つので、この表を引かない
_SQUARE = (
    (0x00A9, 0x00A9), (0x00AE, 0x00AE), (0x00BC, 0x00BE), (0x00C6, 0x00C6),
    (0x00E6, 0x00E6), (0x0132, 0x0132), (0x0152, 0x0153), (0x0174, 0x0175),
    (0x01FC, 0x01FD), (0x026F, 0x0271), (0x02A3, 0x02A5), (0x0389, 0x0389),
    (0x03D0, 0x03D1), (0x03D5, 0x03D5), (0x03DB, 0x03DB), (0x0409, 0x040A),
    (0x0416, 0x0416), (0x0428, 0x0429), (0x042B, 0x042B), (0x042E, 0x042E),
    (0x0436, 0x0436), (0x0448, 0x0449), (0x044E, 0x044E), (0x0459, 0x045A),
    (0x0464, 0x0464), (0x0468, 0x0468), (0x046C, 0x046C), (0x0478, 0x0479),
    (0x047C, 0x047C), (0x0496, 0x0497), (0x04A6, 0x04A6), (0x04BC, 0x04BC),
    (0x04BE, 0x04BE), (0x04C1, 0x04C1), (0x04D4, 0x04D4), (0x04DC, 0x04DC),
    (0x04F8, 0x04F8), (0x051C, 0x051D), (0x1E3F, 0x1E3F), (0x1E80, 0x1E85),
    (0x2001, 0x2001), (0x2003, 0x2003), (0x2014, 0x2016), (0x2020, 0x2021),
    (0x2023, 0x2023), (0x2025, 0x2026), (0x2030, 0x2031), (0x203B, 0x203C),
    (0x2042, 0x2042), (0x2047, 0x2049), (0x2051, 0x2051), (0x20A5, 0x20A5),
    (0x20A7, 0x20A9), (0x20AF, 0x20AF), (0x2100, 0x2103), (0x2105, 0x2106),
    (0x2109, 0x210D), (0x2110, 0x2110), (0x2112, 0x2113), (0x2115, 0x2117),
    (0x2119, 0x211B), (0x211D, 0x211D), (0x2120, 0x2121), (0x2124, 0x2124),
    (0x2128, 0x2128), (0x212B, 0x212D), (0x212F, 0x2131), (0x2133, 0x2135),
    (0x213B, 0x213B), (0x2150, 0x216B), (0x2170, 0x217B), (0x217F, 0x2180),
    (0x2182, 0x2182), (0x2188, 0x2189), (0x2190, 0x2194), (0x2196, 0x219A),
    (0x21C4, 0x21C6), (0x21CB, 0x21CC), (0x21D0, 0x21D0), (0x21D2, 0x21D2),
    (0x21D4, 0x21D4), (0x21E6, 0x21E9), (0x2200, 0x2200), (0x2203, 0x2203),
    (0x2207, 0x2207), (0x221D, 0x221E), (0x222F, 0x2230), (0x2234, 0x2235),
    (0x223D, 0x223D), (0x22D8, 0x22D9), (0x2307, 0x2307), (0x2312, 0x2312),
    (0x239B, 0x23AD), (0x23B0, 0x23B1), (0x23BE, 0x23CC), (0x23CE, 0x23CE),
    (0x2423, 0x2423), (0x244A, 0x244A), (0x2460, 0x24FE), (0x2500, 0x2595),
    (0x25A0, 0x25A2), (0x25AA, 0x25B3), (0x25B6, 0x25B7), (0x25BC, 0x25BD),
    (0x25C0, 0x25C1), (0x25C6, 0x25C7), (0x25C9, 0x25C9), (0x25CB, 0x25CC),
    (0x25CE, 0x25D3), (0x25E2, 0x25E6), (0x25EF, 0x25EF), (0x2600, 0x2603),
    (0x2605, 0x2606), (0x260E, 0x260F), (0x2616, 0x2617), (0x261C, 0x2620),
    (0x2640, 0x2640), (0x2642, 0x2642), (0x264D, 0x264D), (0x264F, 0x264F),
    (0x2651, 0x2651), (0x2654, 0x266F), (0x2672, 0x267D), (0x2701, 0x2704),
    (0x2708, 0x2709), (0x270E, 0x2713), (0x271A, 0x271A), (0x273F, 0x2740),
    (0x2756, 0x2756), (0x2776, 0x2794), (0x2799, 0x2799), (0x279C, 0x27A1),
    (0x27A4, 0x27A6), (0x27A8, 0x27AC), (0x27AF, 0x27AF), (0x27B1, 0x27B1),
    (0x27B3, 0x27BE), (0x2934, 0x2935), (0x29BF, 0x29BF), (0x29FA, 0x29FB),
    (0x2C72, 0x2C73),
)
_SQUARE_CODES = frozenset(code for first, last in _SQUARE for code in range(first, last + 1))
#: 表に無い字を太字で数える時の倍率 (= 測った書体の、小文字の平均。表に在る字は太字の表で数える)
_BOLD = {"any": 1.14, "arial": 1.10, "mono": 1.0}


def advance(character: str, bold: bool = False, family: str = "") -> float:
    """How far one character moves the line along, as a fraction of the type size."""
    if ord(character) > 0x2E7F:
        return 1.0
    name = family.strip().lower()
    group = next((table for head, table in _FAMILY.items() if name.startswith(head)), "any")
    if ord(character) in _SQUARE_CODES and group != "mono":
        return 1.0
    if bold:
        return _ADVANCE_BOLD_OF[group].get(character, _ADVANCE_OTHER * _BOLD[group])
    return _ADVANCE_OF[group].get(character, _ADVANCE_OTHER)
