"""The sizes of one use of type (`Type`), and the named choices a look can pick. Read by `Theme` and `theme_from`."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Type:
    """The sizes of one use: its type in points, and how tightly it sets what stands round the type.

    `minimum` is the floor anything printed must clear.
    """

    title: float = 24
    heading: float = 16
    #: 流れ図の段の名前・線表のレーンの名前と、段の間の向き
    stage: float = 14
    marker: float = 28
    body: float = 12
    #: 出所と脚注、絵の下の説明だけ。頁の中身 (= 箱の本文、線表の名前) には使わない ― 席から
    #: 読める下限で、実物のデッキでは「文字が小さい」と差し戻された
    caption: float = 10
    minimum: float = 10
    family: str = "Meiryo"
    #: 余白と間隔の倍率 (= `read` の値の何倍か。物の内側と、物どうしの間に掛かる)
    tight: float = 1.0
    #: 余白と間隔のうち、1 つずつ決めた物 (= 名前と EMU。倍率より勝つ)。書けるのは案件の名前付きの使い方だけ
    spaced: tuple[tuple[str, int], ...] = ()
    #: 案件が書いた `band` と `display` と `statement` と `tag` と `kicker` (= 書かなければ None で、下の 5 つが他の役から出す)
    band_set: float | None = None
    display_set: float | None = None
    statement_set: float | None = None
    tag_set: float | None = None
    kicker_set: float | None = None
    #: この使い方が選んだ本体の箱の高さ (= `BOX_HEIGHTS`)。書かなければ None で、資料の `[theme] box_height`
    #: に倣う。案件が読み込む時 (= `theme_from`) に、書かなかった使い方へ資料の値が入る
    box_height_set: str | None = None
    #: この使い方が選んだ表の見た目 (= `TABLE_LOOKS`)。`box_height_set` と同じ作りで、書かなければ資料の
    #: `[theme] table_look` に倣う
    table_look_set: str | None = None
    #: この使い方の行の高さ (= 字の大きさに対する倍率)。書いた時だけ、見積りと書き出しの行間の両方がこの値に
    #: なる (= 描かれる行間が書体に依らない)。書かなければ見積りは `LEADING`、行間は書体任せ (= 今まで)
    leading_set: float | None = None

    @property
    def band(self) -> float:
        """条件と結論の帯の字。**書かなければ見出し。**

        帯の字と、カードの見出しは別の役 ― 見出しを 10.5 に下げる頁でも、帯は 16 のまま置ける。帯の高さは
        この大きさから割る (= `_furniture`)。
        """
        return self.heading if self.band_set is None else self.band_set

    @property
    def display(self) -> float:
        """特大の字 (= 頁の主役の数字。`compose` の文章の `role = "display"`)。**書かなければ題の 2 倍。**

        人が 1 番に選んだ資料 (= 見本の集まり) では、頁の主役の数字は題のおよそ 2〜3 倍で置かれていた。
        書かなければ題から出すので、案件が題の大きさを変えれば付いて行き、使い方 (= `present` / `sheet`) の
        比も保つ。
        """
        return self.title * 2 if self.display_set is None else self.display_set

    @property
    def statement(self) -> float:
        """頁の主役の 1 文 (= 目指す姿のような、大きく置く文。`compose` の文章の `role = "statement"`)。**書かなければ題の 1.5 倍。**

        `display` が数字の役で題の 2 倍なのに並べる、文の役。題から出すので、案件が題の大きさを変えれば付いて行き、
        使い方 (= `present` / `sheet`) の比も保つ。
        """
        return self.title * STATEMENT_SCALE if self.statement_set is None else self.statement_set

    @property
    def tag(self) -> float:
        """札 (= カードの `tag = true`) の字。**書かなければ見出し。**

        札は、カードの見出しより大きく置く頁がある (= 札は段の名前で、見出しより目立たせたい)。同じ
        `heading` の役のままでは、見出しを下げると札も下がるので、別の役に分ける。札の高さを数える側
        (= `card_text`) と、描く側 (= `Page.boxes`) が同じ値を読む。
        """
        return self.heading if self.tag_set is None else self.tag_set

    @property
    def kicker(self) -> float:
        """題の上の小さい字 (= 章の番号と名前)。**書かなければ出所の字。**

        題の左に同じ行で置く資料 (= `[theme] kicker = "beside"`) では、書かなければ題の字 (= `Theme.kicker_size`。
        置き場は `Type` からは見えないので、置き場で変わる既定はそちらが持つ)。題より小さくして差し色の見出しに
        見せる資料のための口で、上に置く時は、題の上の段の高さもこの大きさに付いて行く (= `_furniture`)。
        """
        return self.caption if self.kicker_set is None else self.kicker_set

    @property
    def plan(self) -> tuple[float, ...]:
        """線表の文字 (= 棒・印・帯・期間・日付の名前) の大きさ、大きい順。

        **頁に収まる最初の大きさ**を採る ― 余った高さは文字にも配り、詰まった頁は本文の大きさで
        組む。これより小さくはしない。段の名前の大きさと本文の大きさの 2 つから出るので、どちらかを
        案件が変えれば線表も付いて行く。
        """
        return tuple(sorted({self.stage, self.body}, reverse=True))


#: 資料の使い方ごとの文字の大きさ。`read` は手元で読ませる資料 (= 既定)、`present` は映して話す
#: 資料 ― 離れた席から読むので全部が 1.3〜1.5 倍で、載る量はそのぶん減る (= 要点だけを載せる)。
#: `sheet` は紙 1 枚で読ませる頁 (= 企画書の 1 枚、詳細を詰めた 1 枚) ― 手元で近くから読むので全部が
#: 0.75 倍で、余白と間隔も同じ比で詰まる。映す頁には使わない (= 席からは読めない)。
#: 案件は `[theme] use` でどれかを選び、自分の使い方を名前付きで足せる (= `[theme.uses]`)。
#: 資料 (= manifest) と頁は、その名前のどれかを `use` で名指して選ぶ
USES = {
    "read": Type(),
    "present": Type(title=32, heading=24, stage=20, marker=36, body=18, caption=14, minimum=14),
    "sheet": Type(title=18, heading=12, stage=10, marker=21, body=9, caption=8, minimum=8, tight=0.75),
}
#: 題の上の小さい字 (= 章の番号と名前) の置き場。`above` は題の上に小さく (= 既定)、`beside` は題の左に
#: 同じ行で、差し色の太字で置く。資料全体の見た目なので案件が `[theme] kicker` で決め、頁ごとには変えられない
KICKERS = ("above", "beside")
#: 本体の箱の高さ。`text` は箱ごとに字の分の高さ (= 既定。頁の下が空くことがある)、`page` は本体が持つ高さを
#: 箱の数で分け合って使い切る (= 字の分を超えたぶんを、同じ列の箱が等しく受ける)、`middle` は箱の高さは
#: `text` と同じで、本体に置いた物の塊を本体の縦の中央に置く (= 余りが上と下に半分ずつ)。資料全体の見た目
#: なので案件が `[theme] box_height` で決め、使い方ごと (= `[theme.uses.<名前>]`) にも選べるが、頁ごとには
#: 変えられない
BOX_HEIGHTS = ("text", "page", "middle")
#: カードの見た目。`filled` は地を色で塗る (= 既定)、`outlined` は地をほぼ紙の色にして、色は枠と見出しの字が
#: 持つ (= 色の役が同じなら、枠と見出しの色も同じ)。案件が `[theme] card_look` で決める
CARD_LOOKS = ("filled", "outlined")
#: 線表の棒の見た目。`filled` は地を色で塗る (= 既定)、`outlined` はカードの `outlined` と同じ色の決まりで、地を
#: ほぼ紙の色にして色は枠が持つ (= 色の役が同じなら、カードと棒が同じ見た目)。案件が `[theme] bar_look` で決める
BAR_LOOKS = ("filled", "outlined")
#: 内容未定 (= `tentative`) の物の見た目。`muted` は灰の点線の枠と灰の字 (= 既定。色の役は言わない)、`toned` は
#: 点線のまま、枠と字を色の役の色にする (= 決まった物と同じ色の意味を保つ。地は紙の色)。案件が
#: `[theme] tentative_look` で決める
TENTATIVE_LOOKS = ("muted", "toned")
#: 条件の帯と結論の帯の見た目。`plain` は枠の無い帯 (= 既定)、`outlined` は枠と色を持つ (= 上は紙の地に
#: 差し色の枠と字、下は灰)。案件が `[theme] band_look` で決める
BAND_LOOKS = ("plain", "outlined")
#: 絵の下の名の見た目。`plain` は出所と同じ小さい灰の字 (= 既定。絵の読み方を添える)、`label` は本文の色の太字で
#: `compose` の `role = "label"` と同じ大きさ (= 絵が何かを示す名。灰の字だと読み飛ばされる)。案件が
#: `[theme] caption_look` で決める
CAPTION_LOOKS = ("plain", "label")
#: 表の見た目。`accent` は見出しの行を差し色で塗り、本文を 1 行おきに薄く敷く (= 既定。罫線は引かない)、
#: `plain` は見出しの行を灰の地に本文の色の太字にして、本文は紙の色のまま、どのセルにも灰の罫線を引く。
#: 資料全体の見た目なので案件が `[theme] table_look` で決め、使い方ごと (= `[theme.uses.<名前>]`) にも選べる
#: (= 表ごと・頁ごとには選べない)
TABLE_LOOKS = ("accent", "plain")
#: 案件が 1 つずつ上書きできる大きさの役 (= `[theme.type]`)。向きの字と下限は使い方が決める
SIZED = ("title", "heading", "stage", "body", "caption")
#: そのほか、案件が書ける役 (= `[theme.type]`)。書かなければ他の役から出る (= `Type.band` と `Type.tag` は
#: 見出し、`Type.display` は題の 2 倍、`Type.statement` は題の 1.5 倍、`Type.kicker` は出所の字か題の字)。書いた値は
#: `Type` の `<名前>_set` に入る
DERIVED = ("band", "display", "statement", "tag", "kicker")
#: 書かなければ、頁の主役の 1 文 (= `Type.statement`) は題のこの倍の大きさ
STATEMENT_SCALE = 1.5
#: 行の高さの見積り (= 字の大きさに対する倍率)。案件が `leading` を書かなければ、これで数え、行間は書体に任せる
#: (= Meiryo is drawn by PowerPoint with a line of 1.5 times its size, its Windows ascent plus descent)
LEADING = 1.5
#: 案件が書ける `leading` の幅 (= 1 より詰めると行が重なり、2 を越えると行の間が段落の間に見える)
LEADINGS = (1.0, 2.0)
#: 案件が書ける `band_wash` の幅 (= `band_look = "outlined"` の条件の帯の地に、差し色を紙へ混ぜる割合)。0 は紙 (= 既定)、
#: 上の端は結論の帯と同じ透け方 (= `Palette.BAND_WASH`。条件の帯がこの地だった頃、読み手には「水色」と見えた)
BAND_WASHES = (0.0, 0.12)
#: 案件が書ける `strong_line` の幅 (pt)。太枠 (= `strong = true` の箱と入れ物) の線の太さで、書かなければ道具の
#: 既定 (= `Spacing.strong_line`、2.25pt)。グラフの折れ線は変えない
STRONG_LINES = (1.5, 8.0)
#: 使い方の倍率が掛かる余白と間隔 (= 物の内側と、物どうしの間、字に添える小さい物)。頁の縁の余白と
#: 線の太さには掛からない ― 縁は資料のどの頁でも同じ所に在り、線は細くすると消える
TIGHTENED = ("gap_s", "gap_m", "gap_l", "gap_x", "gap_y", "band_gap", "title_gap", "pad", "cell_pad_y", "cell_pad_x",
             "text_inset", "bar_pad_x", "bar_pad_y", "bar_gap", "row_gap", "mark", "icon", "figure_floor", "chevron_point", "swatch")
#: 案件の名前付きの使い方が 1 つずつ決められる余白と間隔 (= `[theme.uses.<名前>.spacing]`、cm で書く)。
#: 条件の帯 (= `band_height`) と結論の帯 (= `conclusion_height`) の高さは、書けば字に比例しない
SPACED = ("margin_x", "margin_top", "margin_bottom", "gap_s", "gap_m", "gap_l", "gap_x", "gap_y", "band_gap", "title_gap",
          "pad", "cell_pad_y", "cell_pad_x", "text_inset", "bar_pad_x", "bar_pad_y", "bar_gap",
          "row_gap", "band_height", "conclusion_height", "figure_floor")


#: 道具が持つ色の役 (= 頁の `tone` にいつでも書ける名前)。案件はこのほかに、意味の名前を付けた
#: 地を `[theme.grounds]` で宣言できる
ROLES = ("box", "band", "tint", "accent", "good", "bad")
#: 入れ物 (`panel`) だけが選べる白い地の名前 (= 紙の色そのもの)。色の役ではないが、案件が同じ名前の地を宣言すると
#: 隠されるので、`[theme.grounds]` にも書けない
PAPER = "paper"
