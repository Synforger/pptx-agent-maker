"""Taking a PowerPoint edit back into the manifest (= `review --apply`).

人が触るのは PowerPoint で、差分を manifest に戻すのはエージェント。ここは直しの種類ごとに
写し方が正しいこと、取り込んだ後に焼き直すと直した版と同じに読めること、確かめで止まった時は
何も書かないことを見る。直しは python-pptx で開いて保存して作る (= 保存のたびに全部の部品が
書き直されるので、直していない頁が「変わっていない」と読めるかも同時に見ている)。
"""

from __future__ import annotations

#: its pages are the extras alone, so it asks for the body-less test type (= `tests/conftest.py`)
BARE_PAGE_TYPE = True

import io
import json
import re
import shutil
import sys
import tempfile
import tomllib
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.util import Emu

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker._common.slide import read  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from pptx_agent_maker.project.files.state_folder import STATE  # noqa: E402
from pptx_agent_maker.review.take import apply as applying  # noqa: E402
from deck.test_swap import arranged_by_hand  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"

W1 = '''specimen = "specimen.pptx"
out = "w1.pptx"

[[pages]]
kind = "copy"
page = 1
replace = [["案件名", "見本"], ["第 N 回 進捗報告", "第 1 回"]]

[[pages]]
kind = "declare"
type = "figure"
title = "手法 A の結果"
figure = "dot.png"
conclusion = "A はこう読める"

# 持ち込んだ頁 (= 手で並べた絵 3 枚と表)
[[pages]]
kind = "import"
deck = "w0.pptx"
page = 1

[[pages]]
kind = "declare"
type = "bare"
title = "まとめ"
why = "決める事を 2 つに絞る頁"
cards = [["一", "いち"], ["二", "に"]]
'''

#: 頁を `[[pages.rows]]` の副の表で書いた頁 (= 入れ子の見本はこの書き方) と、インラインで書いた頁
W2 = '''specimen = "specimen.pptx"
out = "w2.pptx"

[[pages]]
kind = "declare"
type = "compose"
title = "副の表で書いた頁"
conclusion = "c"

[[pages.rows]]
[[pages.rows.cells]]
card = { heading = "いち", body = "ほんぶん" }
[[pages.rows.cells]]
figure = "wide.png"

[[pages]]
kind = "declare"
type = "compose"
title = "インラインで書いた頁"
conclusion = "d"
rows = [ { cells = [ { card = { heading = "に", body = "ほん" } }, { figure = "wide.png" } ] } ]
'''

#: グラフの頁と、グラフの無い頁
W3 = '''specimen = "specimen.pptx"
out = "w3.pptx"

[[pages]]
kind = "declare"
type = "compose"
title = "グラフの頁"
conclusion = "c"
rows = [ { cells = [ { chart = { kind = "column", categories = ["Q1", "Q2"], series = [{ name = "N", values = [3, 5] }], y = "orders", x = "quarter" } }, { card = { heading = "いち", body = "ほんぶん" } } ] } ]

[[pages]]
kind = "declare"
type = "compose"
title = "グラフの無い頁"
conclusion = "d"
rows = [ { cells = [ { card = { heading = "に", body = "ほん" } }, { figure = "wide.png" } ] } ]
'''

#: 同じ語が 2 つの箱に在る頁
W4 = '''specimen = "specimen.pptx"
out = "w4.pptx"

[[pages]]
kind = "declare"
type = "compose"
title = "同じ語の頁"
conclusion = "c"
rows = [ { cells = [ { card = { heading = "同じ", body = "ひとつめ" } }, { card = { heading = "同じ", body = "ふたつめ" } }, { figure = "wide.png" } ] } ]
'''


class TakingAnEditIn(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = create(Path(self.tmp.name) / "project")
        for name in ("dot.png", "wide.png"):
            shutil.copy(DATA / name, self.root / "assets" / name)
        arranged_by_hand(self.root / "w0.pptx")
        (self.root / "w1.toml").write_text(W1, encoding="utf-8")
        self.assertEqual(self._run("build", str(self.root), "w1", "--skip-checks")[0], 0)
        self.deck = self.root / "w1.pptx"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run(self, *argv: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue() + err.getvalue()

    def _apply(self, deck: str = "w1") -> tuple[int, str]:
        return self._run("review", str(self.root), f"{deck}.pptx", "--apply")

    def _pages(self, manifest: str = "w1") -> list[dict]:
        return tomllib.loads((self.root / f"{manifest}.toml").read_text(encoding="utf-8"))["pages"]

    def _edit(self, change) -> None:
        deck = Presentation(str(self.deck))
        change(deck)
        deck.save(str(self.deck))

    @staticmethod
    def _retext(deck, old: str, new: str) -> None:
        for slide in deck.slides:
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        for run in paragraph.runs:
                            if run.text == old:
                                run.text = new
                                return
        raise AssertionError(f"{old!r} is not on the deck")

    def _rebuilds_as_edited(self) -> None:
        """取り込んだ後の build は止まらず、直した版と同じ文言で焼ける。"""
        edited = [p.texts() for p in read(self.deck)]
        code, said = self._run("build", str(self.root), "w1", "--skip-checks")
        self.assertEqual(code, 0, said)
        self.assertEqual([p.texts() for p in read(self.deck)], edited)

    def test_words_on_a_declared_page_go_into_the_declaration(self) -> None:
        self._edit(lambda d: self._retext(d, "手法 A の結果", "手法 A の結果 (改)"))
        code, said = self._apply()
        self.assertEqual(code, 0, said)
        pages = self._pages()
        self.assertEqual(pages[1]["title"], "手法 A の結果 (改)")
        self.assertNotIn("replace", pages[1], "the declaration should say it, not a replacement")
        self.assertEqual(pages[2]["kind"], "import", "an untouched page was rewritten")
        self._rebuilds_as_edited()

    def test_words_that_a_replacement_put_there_move_the_replacement(self) -> None:
        self._edit(lambda d: self._retext(d, "見本", "新しい表紙"))
        self.assertEqual(self._apply()[0], 0)
        self.assertIn(["案件名", "新しい表紙"], self._pages()[0]["replace"])
        self._rebuilds_as_edited()

    def test_words_in_a_new_place_keep_the_page_as_edited(self) -> None:
        """人が新しい場所に文章を足した頁は、manifest では書けない ― 直した版を正にする。"""
        def add_box(deck):
            box = deck.slides[3].shapes.add_textbox(Emu(900000), Emu(5000000),
                                                    Emu(4000000), Emu(400000))
            box.text_frame.paragraphs[0].add_run().text = "新しく足した一文"
        self._edit(add_box)
        code, said = self._apply()
        self.assertEqual(code, 0, said)
        page = self._pages()[3]
        self.assertEqual(page["kind"], "import")
        self.assertTrue(page["deck"].startswith("_edits/"))
        self.assertEqual("決める事を 2 つに絞る頁", page["why"], "the note of the page was lost with the declaration")
        self._rebuilds_as_edited()
        self.assertIn("新しく足した一文", [t for p in read(self.deck) for t in p.texts()])

    def test_a_picture_swapped_on_an_imported_page_goes_into_assets(self) -> None:
        with zipfile.ZipFile(self.deck) as archive:
            items = {i.filename: archive.read(i) for i in archive.infolist()}
        order = [n for n in items if n.startswith("ppt/slides/_rels/")]
        third = sorted(order, key=lambda n: int(n.split("slide")[-1].split(".")[0]))
        rels = next(items[n].decode() for n in third
                    if "image" in items[n].decode() and b"a:tbl" in items[n.replace("_rels/", "").replace(".rels", "")])
        media = rels.split('media/')[1].split('"')[0]
        items[f"ppt/media/{media}"] = (DATA / "dot.png").read_bytes()
        with zipfile.ZipFile(self.deck, "w") as archive:
            for name, data in items.items():
                archive.writestr(name, data)
        code, said = self._apply()
        self.assertEqual(code, 0, said)
        page = self._pages()[2]
        self.assertEqual(len(page["pictures"]), 3)
        for name in page["pictures"]:
            self.assertTrue((self.root / "assets" / "w1" / name).is_file())
        self._rebuilds_as_edited()

    def test_a_page_added_in_powerpoint_is_taken_in_where_it_stands(self) -> None:
        def add_page(deck):
            slide = deck.slides.add_slide(deck.slide_layouts[0])
            box = slide.shapes.add_textbox(Emu(900000), Emu(900000), Emu(4000000), Emu(400000))
            box.text_frame.paragraphs[0].add_run().text = "足した頁"
        self._edit(add_page)
        self.assertEqual(self._apply()[0], 0)
        pages = self._pages()
        self.assertEqual(len(pages), 5)
        self.assertEqual((pages[4]["kind"], pages[4]["page"]), ("import", 5))
        self._rebuilds_as_edited()

    def test_a_page_removed_in_powerpoint_leaves_the_manifest(self) -> None:
        def remove_last(deck):
            ids = deck.slides._sldIdLst
            ids.remove(ids[-1])
        self._edit(remove_last)
        self.assertEqual(self._apply()[0], 0)
        self.assertEqual([p["kind"] for p in self._pages()], ["copy", "declare", "import"])
        self._rebuilds_as_edited()

    def test_a_take_that_would_not_read_as_edited_writes_nothing(self) -> None:
        """⚠ 確かめが効いていることを、わざと頁を落とす書き換えで見る。"""
        self._edit(lambda d: self._retext(d, "手法 A の結果", "手法 A の結果 (改)"))
        before = (self.root / "w1.toml").read_bytes()
        rewrite = applying._rewrite
        with mock.patch.object(applying, "_rewrite",
                               side_effect=lambda text, pages: rewrite(text, pages[:-1])):
            code, said = self._apply()
        self.assertEqual(code, 1)
        self.assertIn("nothing was written", said)
        self.assertEqual((self.root / "w1.toml").read_bytes(), before)
        self.assertEqual(self._run("build", str(self.root), "w1")[0], 1,
                         "the edited deck should still be protected after a refused take")

    def _record(self, *, kept: bool = False) -> list[dict]:
        """The lines of the record, without the pages that came through unchanged unless asked for."""
        path = self.root / STATE / "reviews.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []
        return rows if kept else [row for row in rows if row["how"] != "kept"]

    def test_each_page_taken_in_leaves_a_line_with_its_words_and_both_versions(self) -> None:
        """取り込んだ頁ごとに 1 行。何がどう直ったかと、直す前と後の版の在処が残る (= 好みを後から集める側が読む)。"""
        self._edit(lambda d: self._retext(d, "手法 A の結果", "手法 A の結果 (改)"))
        code, said = self._apply()
        self.assertEqual(code, 0, said)
        self.assertIn(f"recorded page by page in {STATE}/reviews.jsonl", said)
        [row] = self._record()
        self.assertEqual(("words", 2, 2, 2, "w1.pptx", "w1.toml"),
                         (row["how"], row["page"], row["printed"], row["built_page"], row["deck"], row["manifest"]))
        self.assertEqual([["手法 A の結果", "手法 A の結果 (改)"]], row["words"])
        before, after = self.root / row["before"], self.root / row["after"]
        self.assertTrue(before.is_file() and after.is_file())
        self.assertIn("手法 A の結果", [t for page in read(before) for t in page.texts()])
        self.assertIn("手法 A の結果 (改)", [t for page in read(after) for t in page.texts()])
        self.assertTrue(row["at"])

    def test_the_way_each_page_was_taken_in_is_named(self) -> None:
        def edit(deck):
            box = deck.slides[3].shapes.add_textbox(Emu(900000), Emu(5000000), Emu(4000000), Emu(400000))
            box.text_frame.paragraphs[0].add_run().text = "新しく足した一文"
            slide = deck.slides.add_slide(deck.slide_layouts[0])
            slide.shapes.add_textbox(Emu(900000), Emu(900000), Emu(4000000), Emu(400000)) \
                .text_frame.paragraphs[0].add_run().text = "足した頁"
            ids = deck.slides._sldIdLst
            ids.remove(ids[1])
        self._edit(edit)
        code, said = self._apply()
        self.assertEqual(code, 0, said)
        rows = {row["how"]: row for row in self._record()}
        self.assertEqual({"edited", "added", "removed"}, set(rows))
        self.assertIn(["", "新しく足した一文"], rows["edited"]["words"])
        self.assertEqual((None, 2), (rows["removed"]["page"], rows["removed"]["built_page"]))
        self.assertEqual((4, None), (rows["added"]["page"], rows["added"]["built_page"]))
        self.assertIn(["", "足した頁"], rows["added"]["words"])

    def test_a_page_that_came_through_unchanged_leaves_a_kept_line(self) -> None:
        """人の手を通って直されなかった頁も 1 行残る (= 良いと読める頁の候補を、後から集める側が拾う)。"""
        self._edit(lambda d: self._retext(d, "手法 A の結果", "手法 A の結果 (改)"))
        self.assertEqual(self._apply()[0], 0)
        rows = self._record(kept=True)
        kept = [row for row in rows if row["how"] == "kept"]
        self.assertEqual(len(read(self.root / "w1.pptx")) - 1, len(kept))
        self.assertNotIn(2, [row["page"] for row in kept])
        self.assertEqual([[]] * len(kept), [row["words"] for row in kept])
        self.assertTrue(all(row["page"] == row["built_page"] and row["before"] and row["after"] for row in kept))

    def test_a_refused_take_records_nothing(self) -> None:
        self._edit(lambda d: self._retext(d, "手法 A の結果", "手法 A の結果 (改)"))
        rewrite = applying._rewrite
        with mock.patch.object(applying, "_rewrite", side_effect=lambda text, pages: rewrite(text, pages[:-1])):
            self.assertEqual(self._apply()[0], 1)
        self.assertEqual([], self._record(kept=True))
        self.assertEqual([], list((self.root / "_edits").glob("*-built.pptx")))

    def test_a_second_take_adds_its_lines_after_the_first(self) -> None:
        self._edit(lambda d: self._retext(d, "手法 A の結果", "手法 A の結果 (改)"))
        self.assertEqual(self._apply()[0], 0)
        self.assertEqual(self._run("build", str(self.root), "w1", "--skip-checks")[0], 0)
        self._edit(lambda d: self._retext(d, "まとめ", "まとめ (改)"))
        self.assertEqual(self._apply()[0], 0)
        self.assertEqual([["手法 A の結果", "手法 A の結果 (改)"], ["まとめ", "まとめ (改)"]],
                         [row["words"][0] for row in self._record()])

    def test_a_page_written_as_sub_tables_stays_as_written_when_another_page_is_edited(self) -> None:
        """`[[pages.rows]]` は頁の中の表で、頁の区切りではない ― 変わらない頁の塊は最後まで残る。"""
        (self.root / "w2.toml").write_text(W2, encoding="utf-8")
        self.assertEqual(self._run("build", str(self.root), "w2", "--skip-checks")[0], 0)
        deck = Presentation(str(self.root / "w2.pptx"))
        self._retext(deck, "ほん", "ホン")
        deck.save(str(self.root / "w2.pptx"))
        code, said = self._apply("w2")
        self.assertEqual(code, 0, said)
        written = (self.root / "w2.toml").read_text(encoding="utf-8")
        self.assertIn("[[pages.rows.cells]]", written, "the page written as sub-tables was cut or rewritten")
        pages = self._pages("w2")
        self.assertEqual(2, len(pages))
        self.assertEqual("ほんぶん", pages[0]["rows"][0]["cells"][0]["card"]["body"])
        self.assertEqual("ホン", pages[1]["rows"][0]["cells"][0]["card"]["body"])

    def _chart_values(self, deck: str) -> list[str]:
        """The numbers each chart part of the deck holds, in the order of the parts."""
        with zipfile.ZipFile(self.root / f"{deck}.pptx") as archive:
            parts = sorted(n for n in archive.namelist() if re.fullmatch(r"ppt/charts/chart\d+\.xml", n))
            return [v for n in parts for v in re.findall(r"<c:v>(.*?)</c:v>", archive.read(n).decode("utf-8"))]

    def _built_with_a_chart(self) -> None:
        (self.root / "w3.toml").write_text(W3, encoding="utf-8")
        self.assertEqual(self._run("build", str(self.root), "w3", "--skip-checks")[0], 0)

    def test_a_chart_whose_numbers_were_edited_is_not_taken_in_as_unchanged(self) -> None:
        """グラフの値の直しは、頁の XML にも文言にも出ない ― 黙って失わず、`compose` の頁なら系列の `values` に書く。"""
        self._built_with_a_chart()
        deck = Presentation(str(self.root / "w3.pptx"))
        data = CategoryChartData()
        data.categories = ["Q1", "Q2"]
        data.add_series("N", (30, 5))
        next(s for s in deck.slides[0].shapes if s.has_chart).chart.replace_data(data)
        deck.save(str(self.root / "w3.pptx"))
        edited = self._chart_values("w3")
        code, said = self._apply("w3")
        self.assertEqual(code, 0, said)
        self.assertEqual("declare", self._pages("w3")[0]["kind"], "the page was frozen though its numbers can be said")
        self.assertEqual([30, 5], self._pages("w3")[0]["rows"][0]["cells"][0]["chart"]["series"][0]["values"])
        code, said = self._run("build", str(self.root), "w3", "--skip-checks")
        self.assertEqual(code, 0, said)
        self.assertEqual(edited, self._chart_values("w3"), "the next build put the old numbers back")

    def test_a_chart_whose_axis_title_or_title_was_edited_is_not_taken_in_as_unchanged(self) -> None:
        """軸の題とグラフの題は宣言の `x`・`y` と題が持つ値 ― 頁の文言には出ないが、直しを黙って失わない。"""
        def axis(chart) -> None:
            chart.value_axis.axis_title.text_frame.text = "EDITED AXIS"

        def title(chart) -> None:
            chart.has_title = True
            chart.chart_title.text_frame.text = "EDITED TITLE"

        for what, change in (("axis title", axis), ("chart title", title)):
            with self.subTest(what):
                self._built_with_a_chart()
                deck = Presentation(str(self.root / "w3.pptx"))
                change(next(s for s in deck.slides[0].shapes if s.has_chart).chart)
                deck.save(str(self.root / "w3.pptx"))
                code, said = self._apply("w3")
                self.assertEqual(code, 0, said)
                self.assertEqual("import", self._pages("w3")[0]["kind"], f"the edited {what} was dropped")
                self.assertIn("chart", said)
                self._rebuilds_as_edited_chart(what)

    def _rebuilds_as_edited_chart(self, what: str) -> None:
        """取り込んだ後の build は止まらず、直した題をそのまま焼く。"""
        before = self._chart_titles("w3")
        code, said = self._run("build", str(self.root), "w3", "--skip-checks")
        self.assertEqual(code, 0, said)
        self.assertEqual(before, self._chart_titles("w3"), f"the next build put the old {what} back")

    def _chart_titles(self, deck: str) -> list[str]:
        with zipfile.ZipFile(self.root / f"{deck}.pptx") as archive:
            parts = sorted(n for n in archive.namelist() if re.fullmatch(r"ppt/charts/chart\d+\.xml", n))
            return [t for n in parts for t in re.findall(r"<a:t>(.*?)</a:t>", archive.read(n).decode("utf-8"))]

    def test_a_chart_whose_colour_alone_changed_keeps_its_page_declared(self) -> None:
        """グラフで宣言が持つのは系列の名・項目・値だけ ― 書式の違いでは頁を凍らせない (= PowerPoint が書き直す部分)。"""
        self._built_with_a_chart()
        deck = Presentation(str(self.root / "w3.pptx"))
        chart = next(s for s in deck.slides[0].shapes if s.has_chart).chart
        chart.plots[0].series[0].format.fill.solid()
        chart.plots[0].series[0].format.fill.fore_color.rgb = RGBColor(255, 0, 0)
        self._retext(deck, "ほん", "ホン")
        deck.save(str(self.root / "w3.pptx"))
        code, said = self._apply("w3")
        self.assertEqual(code, 0, said)
        self.assertEqual(["declare", "declare"], [p["kind"] for p in self._pages("w3")])

    def test_a_chart_nobody_touched_keeps_its_page_declared(self) -> None:
        """保存し直しだけで変わるグラフの XML の揺れは、直しと読まない。"""
        self._built_with_a_chart()
        deck = Presentation(str(self.root / "w3.pptx"))
        self._retext(deck, "ほん", "ホン")
        deck.save(str(self.root / "w3.pptx"))
        code, said = self._apply("w3")
        self.assertEqual(code, 0, said)
        self.assertEqual(["declare", "declare"], [p["kind"] for p in self._pages("w3")])

    def test_a_word_that_stands_twice_and_was_edited_in_its_second_place_goes_into_the_cell_it_stands_in(self) -> None:
        """同じ語が 2 つの箱に在る `compose` の頁は、図形の名前が言うマスの宣言の中で探すので、後ろの語の直しも書ける。"""
        (self.root / "w4.toml").write_text(W4, encoding="utf-8")
        code, said = self._run("build", str(self.root), "w4", "--skip-checks")
        self.assertEqual(code, 0, said)
        deck = Presentation(str(self.root / "w4.pptx"))
        same = [run for slide in deck.slides for shape in slide.shapes if shape.has_text_frame
                for paragraph in shape.text_frame.paragraphs for run in paragraph.runs if run.text == "同じ"]
        same[1].text = "違う"
        deck.save(str(self.root / "w4.pptx"))
        code, said = self._apply("w4")
        self.assertEqual(0, code, said)
        cells = self._pages("w4")[0]["rows"][0]["cells"]
        self.assertEqual(["同じ", "違う"], [cells[0]["card"]["heading"], cells[1]["card"]["heading"]])
        self.assertNotIn("replace", self._pages("w4")[0])

    def test_nothing_changed_is_said(self) -> None:
        code, said = self._apply()
        self.assertEqual(code, 1)
        self.assertIn("nothing to take in", said)


if __name__ == "__main__":
    unittest.main()
