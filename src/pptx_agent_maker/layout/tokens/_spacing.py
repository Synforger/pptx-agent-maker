"""The distances a page may use (`Spacing`), and the cells a table row may hold besides words: a band, a blank, a merge. Read by `Theme` and the table builders."""

from __future__ import annotations

from dataclasses import dataclass, replace

from pptx_agent_maker.layout.geometry import Rect, cm, pt
from pptx_agent_maker.layout.tokens._type import TIGHTENED, Type, USES


@dataclass(frozen=True)
class Spacing:
    """The only distances a page may use."""

    margin_x: int = cm(1.2)
    margin_top: int = cm(0.9)
    margin_bottom: int = cm(0.9)
    gap_s: int = cm(0.3)
    gap_m: int = cm(0.6)
    gap_l: int = cm(1.0)
    #: `compose` の、同じ段のマスとマスの間 (= `gap_x`) と、段と段の間 (= `gap_y`)。使い方が `gap_m` だけ書けば
    #: 両方がそれに従う (= 書かなければ `gap_m` と同じ)。横の間だけ広げ、縦は詰める頁のための口
    gap_x: int = cm(0.6)
    gap_y: int = cm(0.6)
    #: 題の帯・条件の帯・結論の帯・足元の帯と、本体のあいだ。使い方が `gap_m` だけ書けばそれに従う。
    #: 物どうしの間を詰めても、帯と本体の間は詰めない頁のための口
    band_gap: int = cm(0.6)
    #: 題の帯と、その下の物 (= 条件の帯か本体) のあいだ。書かなければ `band_gap` に従う。題と条件の帯の間は
    #: 広く、条件の帯と本体の間は詰める頁のための口
    title_gap: int = cm(0.6)
    pad: int = cm(0.35)
    #: 題の帯 (= 題の上の小さい字の段 + 題の段)。小さい字の在る頁も無い頁も、帯はこの高さ
    title_height: int = cm(1.5)
    #: そのうち、題の上の小さい字の段
    kicker_height: int = cm(0.5)
    cell_pad_y: int = cm(0.08)
    cell_pad_x: int = cm(0.18)
    #: 文字の枠が左右に自分で取る余白 (= pptx の既定)。文字が使える幅は、枠の幅からこの 2 つぶん狭い
    text_inset: int = cm(0.254)
    #: 条件の帯 (= 題の下) と結論の帯 (= 足元の上) の高さ。書かなければどちらも、帯の字から割った高さ
    band_height: int = cm(1.1)
    conclusion_height: int = cm(1.1)
    footer_height: int = cm(0.7)
    #: 区切りの細い線 (= 題の下、線表の目盛り) と、箱と棒の枠
    hairline: int = pt(1)
    #: 線表の棒 ― 文字のまわりの余白、隣の棒との間、同じレーンの段と段の間
    bar_pad_x: int = cm(0.15)
    bar_pad_y: int = cm(0.12)
    bar_gap: int = cm(0.05)
    row_gap: int = cm(0.15)
    #: 時点の印 (= 菱形) の差し渡し
    mark: int = cm(0.4)
    #: 箱の左上に置くアイコンの一辺 (= 絵はこの正方形に縦横比を保って収める)
    icon: int = cm(1.2)
    #: 高さで詰められた絵が、ここより低くなるなら止まる (= 書かなければアイコンの一辺)。小さくても読める線画を
    #: 置く頁の使い方でだけ下げる口
    figure_floor: int = cm(1.2)
    #: 道のりの矢羽根の、尖った先 (と次の段の切り欠き) の深さ
    chevron_point: int = cm(0.6)
    #: 凡例の色見本の一辺
    swatch: int = cm(0.4)
    #: 強調した箱と棒の枠 (= クリティカルパス、目を集めたい 1 つ)。細い線の倍より太く
    strong_line: int = pt(2.25)

    @property
    def arrow_line(self) -> int:
        """The width of an arrow between cells: half again as thick as a rule, so it reads as what joins them."""
        return self.hairline * 3 // 2


@dataclass(frozen=True)
class Under:
    """What the layout a declared page will sit on already has (= read from the specimen).

    型で組む頁は白紙に描いてから、テンプレートのレイアウトへ向け直す (= どのレイアウトかは `layout`)。
    描く側が知るのは 3 つだけ ― **題の枠が在るか、在ればどこか** (= 在れば題はその枠として書かれ、色と
    書体をテンプレートから継ぎ、題の帯の上下はその枠に合わせる)、**そこに何が印字されるか** (= ロゴや飾り。
    題の帯はその手前で止まる)、**頁に番号を振る資料か** (= 振る資料なら、型の頁もレイアウトの頁番号の枠を
    持つ)。余白と左右の割り方は道具のまま。
    """

    title: bool = False
    #: レイアウトとマスターが印字する物の場所 (= 重なりの検査が「下敷き」と数える物と同じ)
    prints: tuple[Rect, ...] = ()
    #: レイアウトの頁番号の枠の名乗り (= `type` / `sz` / `idx` を、書かれている順のまま)。見本の頁が
    #: 1 枚も頁番号を持たない資料と、レイアウトに枠が無い資料では空 (= 型の頁も番号を持たない)
    number: tuple[tuple[str, str], ...] = ()
    #: 題の枠の場所 (= レイアウトのか、それが場所を書いていなければマスターの)。題の枠が無ければ None
    title_frame: Rect | None = None
    #: レイアウトとマスターが引く線の、名前と場所 (= `prints` にも入っている。題の字を横切る物を名指すのに使う)
    lines: tuple[tuple[str, Rect], ...] = ()
    #: 型の頁が乗るレイアウトの部品の名前 (= `ppt/slideLayouts/` の中。`deck/pages/slides.py` がここへ向け直す)
    layout: str = "slideLayout1.xml"


class Band(str):
    """The words of a row that divides a table: one cell across every column, and the tone it asked for.

    字のまま表を通るので (= 印と濃さのセルと同じ)、表を読む所も置く所も、行が 1 つのセルの行かどうかだけを
    `divides` で問う。`tone` は書かれたまま (= 空は書かれていない)。色の役か `[theme.grounds]` の名前かは、
    地を引ける所 (= `Page.table`) が確かめる。
    """

    tone: str

    def __new__(cls, words: str, tone: str = "") -> "Band":
        cell = super().__new__(cls, words)
        cell.tone = tone
        return cell


def divides(row) -> bool:
    """Whether a row of a table is a band across it (= its one cell is a `Band`), not cells in columns."""
    return len(row) == 1 and isinstance(row[0], Band)


class Blank(str):
    """A table cell left empty on purpose (= `{ blank = true }`): no words at all.

    書き忘れの空 (= `""`・空白) と違い、空けたと書いたマス。字のまま表を通るので (= 印と濃さのセルと同じ)、
    表を置く所は、この型だけを「空でよいマス」として通す。
    """

    def __new__(cls) -> "Blank":
        return super().__new__(cls, "")


class Merge(str):
    """A table cell that is the cell above it (= `{ merge = "up" }`): no words, no ground of its own.

    結合したマスの字・地・字の色は、上のマスの物。何行ぶんかは、下へ続けて書いた数 (= `merged_rows`)。
    向きは今は上だけ (= 横の結合は書けない)。
    """

    def __new__(cls) -> "Merge":
        return super().__new__(cls, "")


def merged_rows(rows) -> dict[tuple[int, int], int]:
    """The cells that stand over the cells under them: (row, column) from 0 → how many rows they cover (= 2 or more).

    `Merge` のマスは、上のマスの続き (= その上が `Merge` なら、さらにその上)。上が無い・上が区切りの行のマスは
    どこにも続かず、ここでは数えない (= 書いた形が正しいかは、表を置く所が確かめる)。
    """
    origin: dict[tuple[int, int], tuple[int, int]] = {}
    spans: dict[tuple[int, int], int] = {}
    for r, row in enumerate(rows):
        if divides(row):
            continue
        for c, cell in enumerate(row):
            if isinstance(cell, Merge) and (r - 1, c) in origin:
                top = origin[(r - 1, c)]
                origin[(r, c)] = top
                spans[top] = spans.get(top, 1) + 1
            else:
                origin[(r, c)] = (r, c)
    return spans


def table_column_count(rows) -> int:
    """How many columns a table has: its widest row of cells (= a band is one cell across them all, and counts none)."""
    return max((len(row) for row in rows if not divides(row)), default=1)


def _furniture(type: Type, kicker: str) -> Spacing:
    """The spacing of a deck set in these sizes: the bands grow with the type that sits in them.

    題の帯・条件と結論の帯・出所の帯の高さは、そこに置く字の大きさに比例する (= 読ませる資料の
    大きさのとき、今までの高さ)。字だけ大きくして帯をそのままにすると、字が帯からはみ出す。

    余白と、物どうしの間隔は、使い方が持つ倍率で決まる (= `Type.tight`。読ませる資料と映す資料は 1 倍で、
    今までの値のまま。紙 1 枚で読ませる頁は字と同じ比で詰まる)。字だけ小さくして間隔をそのままにすると、
    どの箱も中身の倍の高さを取る。使い方が 1 つずつ決めた距離 (= `Type.spaced`) は、倍率より勝つ。

    条件の帯 (= `band_height`) と結論の帯 (= `conclusion_height`) の高さは、使い方が書けば字に比例せず、書いた
    値のまま置く。結論の帯は、書かなければ条件の帯と同じ高さ。

    ⚠ **題の帯は 2 段で、段ごとに自分の字の大きさに比例する** (= 題の上の小さい字の段と、題の段)。
    帯を題の大きさだけで決めていた間は、小さい字だけを大きくした案件で、小さい字が題の頭に乗った。
    小さい字の段は、上に置く資料では小さい字 (= `Type.kicker`) に、題の左に置く資料では出所の字に比例する
    (= 横に置く資料は段を使わず、帯の高さは上に置く時と同じ。小さい字の大きさを変えても帯は動かない)。
    """
    base, read = Spacing(), USES["read"]
    if type.tight != 1:
        base = replace(base, **{name: round(getattr(base, name) * type.tight) for name in TIGHTENED})
    distances = dict(type.spaced)
    if "gap_m" in distances:
        # `gap_m` だけ書いた使い方では、段とマスの間も帯と本体の間も同じ距離のまま (= 今まで)。別に書けば別
        distances = {"gap_x": distances["gap_m"], "gap_y": distances["gap_m"], "band_gap": distances["gap_m"],
                     **distances}
    if "band_gap" in distances:
        # 題の下の間は、別に書かなければ帯と本体の間と同じ (= 今まで)
        distances = {"title_gap": distances["band_gap"], **distances}
    base = replace(base, **distances)
    small = type.kicker if kicker == "above" else type.caption
    step = round(base.kicker_height * small / read.caption)
    said = dict(type.spaced)
    # 帯の高さは、書いた使い方では書いた値のまま ― 字に比例しない帯 (= 上と下で字の大きさが違う) を書くための口。
    # 結論の帯は、書かなければ上の帯と同じ高さ
    band = said["band_height"] if "band_height" in said else round(base.band_height * type.band / read.band)
    return replace(
        base,
        kicker_height=step,
        title_height=step + round((base.title_height - base.kicker_height) * type.title / read.title),
        band_height=band,
        conclusion_height=said.get("conclusion_height", band),
        footer_height=round(base.footer_height * type.caption / read.caption),
    )
