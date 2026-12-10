# 資料の節

`build` が焼いた pptx は、目次の頁があれば、PowerPoint 標準の**節 (section)** を持つ (= pptx の `presentation.xml` の
`p:extLst` の中の `p14:sectionLst`)。PowerPoint のスライド一覧に章ごとの区切りが出て、常駐のプレビューのサイドバーも
同じ節で頁の名前を並べる。読む側と書く側の約束は、この節の XML だけ。

- 節は**目次の頁で始まる**。章を 1 つだけ光らせた目次 (`highlight = N`) は、N 番目の章の名前の節を始める。同じ章を光らせた目次が
  続いても (= 中の段ごとの目次) 節は切らず、別の章を光らせた時だけ新しい節にする
- 章を光らせない目次と、2 つ以上光らせた目次は、その目次の頁の題を名前にした節を始める。最初の目次より前の頁は、最初の頁の題を
  名前にした 1 つの節。複製と輸入の頁は、今の節に入る
- **目次が 1 枚も無い資料は節を書かない** (= `presentation.xml` は節を足す前と変わらない)。型の pptx が持っていた節は、
  頁を組み直すと指す頁が変わるので、いつも置き換える (目次が無ければ外す)
- 節の id は節の位置と名前から決まる値で、組み直しても変わらない

## 目次の木 (customXml)

PowerPoint の節は 1 段しか持てない。目次が持つ親子 (= 章 → 小項目 → 頁) は、pptx の `customXml` に木として書く。常駐のプレビューの
サイドバーは、この木を段ごとに開け閉めする。読む側と書く側の約束は、この XML だけ。

```xml
<pam:outline xmlns:pam="urn:deck-outline:1">
  <pam:node name="表紙の題" kind="group"><pam:slide id="256"/></pam:node>
  <pam:node name="速度と内訳" kind="chapter">
    <pam:slide id="257"/>
    <pam:node name="測り方" kind="part"><pam:slide id="258"/><pam:slide id="259"/></pam:node>
    <pam:node name="内訳" kind="part"><pam:slide id="260"/></pam:node>
  </pam:node>
</pam:outline>
```

- 部品は `customXml/item{N}.xml` (N は空いている番号)。OPC の決まりどおり `customXml/itemProps{N}.xml` (`ds:itemID` は資料と
  位置から決まる GUID)、`customXml/_rels/item{N}.xml.rels`、`presentation.xml` の rels の customXml の rel、
  `[Content_Types].xml` の itemProps の Override が付く。読む側は、根の名前空間 (`urn:deck-outline:1`) で
  この部品を見つける
- `pam:node` は `name` と `kind` を持つ。`pam:slide` の `id` は `presentation.xml` の `p:sldId` の `id`。資料の全部の頁が、
  ちょうど 1 回ずつ、頁の順で出る
- 1 段目は節と同じ区切りと名前で、`kind` は章を 1 つだけ光らせた目次の節が `chapter`、それ以外 (= 章を光らせない・2 つ以上光らせた
  目次の節、最初の目次より前の節) が `group`
- 2 段目の `part` は章の中にだけ在る。同じ章を光らせた `highlight_item = k` の目次の頁から始まり、名前はその章の `buckets` の
  k 番目の小項目の名前。次の `highlight_item` の目次か、同じ章の `highlight_item` の無い目次か、章の終わりで閉じる。章を
  始める目次の頁と、最初の `part` より前の頁、`part` を閉じた目次から先の頁は、`part` に入れず章の直下に並ぶ
- 小項目の下の名前 (= `["小項目", ["下の段"]]` の下の段) は木に入れない
- 目次が 1 枚も無い資料は木も節も書かない。型の pptx や前の build が持っていた木の部品は、頁を組み直すと指す頁が変わるので、いつも
  置き換える (目次が無ければ外す)。ほかの customXml の部品は残す

## 付録の目次

付録の章は目次の `buckets` の最後に書き、付録の頭に次の頁を置く。

```toml
[[pages]]
kind = "declare"
type = "agenda"
appendix = true
```

- この頁は、章を 1 つ光らせた最初の目次の `title`・`buckets`・`look`・`list_marks`・`numbers` を受け取り (= 自分で書いた物はそのまま)、
  最後の章を光らせる。`highlight` と `highlight_item` は書けない。手本になる目次が無ければ、manifest を読めないと言う
- この頁がある資料では、`look = "cards"` の目次の全部が付録の章を `list_only` にする (= 一覧にだけ出て、カードに出ない)。
  自分で `list_only` を書いた目次はそのまま
- 埋めるのは manifest を読む時で、`build`・`titles`・検査は同じ埋めた後の宣言を読む。頁の数と位置は書いたまま

## 札を並びから振る

manifest の一番上に `kicker = "auto"` と書くと、章の中の目次でない頁の札 (`kicker`) が「章の番号-章の中で目次を除いて何枚目 | 章の名前」
になる (= `3-2 | 内訳`)。章の番号は `buckets` の何番目か、名前は ` ― ` の前まで。

- 自分で `kicker` を書いた頁は、書いた札のまま (`kicker = ""` なら札なし)。番号は数える
- 表紙のように章の外にある頁と、目次の頁には振らない。複製と輸入の頁は数えるだけで、札は書き換えない
- 書かない manifest は何も変わらない

## 頁を動かした時の目次の小項目

`move` と常駐のプレビューの並べ替えは、動かした頁に付いて目次の小項目も直す (= 全部の目次の頁の `buckets` に同じ直し)。

- 頁が別の章へ動いたら、元の章の小項目のうち、文字がその頁の題か札の `|` の後ろの短い名前と同じ物を、動いた先の章へ移す。位置は、
  先の章で頁に当たる小項目の並びが頁の並びと同じになる所 (当たる物が無ければ最後)
- 同じ章の中で動いたら、頁に当たる小項目を頁の並びに揃える
- 動かさない物: 頁に当たらない小項目、下の段の名前、`highlight_item` の目次が指す小項目 (= 段の名前)、元の章に同じ名前の頁が
  まだ残る小項目、先の章に同じ名前が既に在る小項目。`buckets` を recipe から受ける目次は書き換えない
- `highlight_item` の番号は、同じ小項目を指すように直す

節と木を決める所は `src/pptx_agent_maker/deck/sections.py` (= 目次の宣言を読むのはこの file だけ)、書く所は `src/pptx_agent_maker/write/sections.py`。
