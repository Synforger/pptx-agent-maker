"""Taking a hand edit of a nested `compose` page back into the cells that drew it (= `review --apply`, by the place a shape's name carries).

図形の名前は、描いたマスの宣言の木の道を持つ。入れ物 (`panel`)・重ねた部品 (`layers`)・表のセル・同じ語が複数の 4 つの形の
頁を、PowerPoint で直した形 (= python-pptx で開いて保存) にして取り込み、**直したマスだけが直り**、焼き直した頁が直した版と
同じに読めることを見る。型で書いた頁 (`flow`) は、今までどおりに取り込める。宣言に言い直せない直し (= 色) は頁を凍らせる。
"""

from __future__ import annotations

#: its pages are the extras alone, so it asks for the body-less test type (= `tests/conftest.py`)
BARE_PAGE_TYPE = True

import copy
import io
import shutil
import sys
import tempfile
import tomllib
import unittest
import zipfile
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Emu

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker._common.slide import read  # noqa: E402
from pptx_agent_maker.layout.parts.elements import name_tag  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from pptx_agent_maker.project.files.manifest import ManifestError  # noqa: E402
from pptx_agent_maker.review.take import apply as applying, placed  # noqa: E402
from pptx_agent_maker.review.take.drawn import DrawnShape  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"

#: 入れ物の中・重ねた部品・表のセル・同じ語が複数、を 1 頁ずつ持つ資料 (= どの頁にも絵が要るので、絵のマスを添える)
NESTED = '''specimen = "specimen.pptx"
out = "nested.pptx"

[[pages]]
kind = "declare"
type = "compose"
title = "入れ物の頁"
conclusion = "c"
rows = [ { cells = [ { card = { heading = "外", body = "そと" } }, { panel = { heading = "箱", rows = [ { cells = [ { card = { heading = "中", body = "なか" } }, { figure = "wide.png" } ] } ] } } ] } ]

[[pages]]
kind = "declare"
type = "compose"
title = "重ねた頁"
why = "上の札を下の札に重ねて見せる"
conclusion = "c"
rows = [ { cells = [ { card = { heading = "下", body = "いち\\nに\\nさん\\nよん\\nご\\nろく\\nなな\\nはち" }, layers = [ { at = [0.5, 0.1], width = 0.4, card = { heading = "上", body = "ちゅう" } } ] }, { figure = "wide.png" } ] } ]

[[pages]]
kind = "declare"
type = "compose"
title = "表の頁"
conclusion = "c"
rows = [ { cells = [ { table = [["名", "値"], ["いち", "ほん"], ["に", { figure = "wide.png", caption = "ず" }]], table_columns = [1, 1] } ] } ]

[[pages]]
kind = "declare"
type = "compose"
title = "同じ語の頁"
conclusion = "c"
rows = [ { cells = [ { card = { heading = "同じ", body = "ひとつめ" } }, { card = { heading = "同じ", body = "ふたつめ" } }, { figure = "wide.png" } ] } ]

[[pages]]
kind = "declare"
type = "compose"
title = "複数行と数の頁"
conclusion = "c"
rows = [ { cells = [ { card = { heading = 1200, body = "あ\\nい\\nう" } }, { chart = { kind = "column", categories = ["Q1", "Q2"], series = [{ name = "N", values = [3, 5] }] } } ] } ]
'''

#: 型をマスに書いた頁 (= `flow` をマスに)。中の図形は、どれも外のマスの道を持つ。外のマスの語と同じ語が、中のノードにも在る
FLOW_IN_A_CELL = '''specimen = "specimen.pptx"
out = "inside.pptx"

[[pages]]
kind = "declare"
type = "compose"
title = "型をマスに書いた頁"
conclusion = "c"
no_figure = "words in boxes are all this page holds"
rows = [ { cells = [ { card = { heading = "同じ", body = "そと" } }, { flow = { stages = [ { name = "始め", nodes = [["同じ", "三つ"], ["分ける", "直す"]] }, { name = "終わり", nodes = [["送る", "順に"]] } ] } } ] } ]
'''

#: 部品 (`[parts.<名前>]`) を名指したマスの頁。部品は展開した後の木で言われるので、頁の宣言の木と道がずれる
PARTS = '''[parts.big]
rows = [ { cells = [ { text = "{figure}" } ] }, { cells = [ { text = "{meaning}" } ] } ]
'''

PART_PAGE = '''specimen = "specimen.pptx"
out = "part.pptx"

[[pages]]
kind = "declare"
type = "compose"
title = "部品の頁"
conclusion = "c"
no_figure = "words are all this page holds"
rows = [ { cells = [ { part = "big", fill = { figure = "98%", meaning = "ほとんど" } }, { card = { heading = "98%", body = "そと" } } ] } ]
'''

#: 型で書いた頁 (= 流れ図)。中の語は、展開した後の木で言われるので、宣言の木とは対応しない
FLOW = '''specimen = "specimen.pptx"
out = "flow.pptx"

[[pages]]
kind = "declare"
type = "flow"
title = "流れの頁"
conclusion = "c"
no_figure = "words in boxes are all this page holds"

[[pages.stages]]
name = "始め"
nodes = [["測る", "三つの大きさ"], ["分ける", "直す・戻す"]]

[[pages.stages]]
name = "終わり"
nodes = [["送る", "順に"]]
'''

#: 同じ語が 2 つの節に在る流れ図 (= 型の頁。どちらの語を直したかは、頁の単位では言えない)
FLOW_TWICE = FLOW.replace('nodes = [["送る", "順に"]]', 'nodes = [["送る", "測る"]]')


class TakingAnEditOfNestedPages(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = create(Path(self.tmp.name) / "project")
        for name in ("dot.png", "wide.png"):
            shutil.copy(DATA / name, self.root / "assets" / name)
        (self.root / "nested.toml").write_text(NESTED, encoding="utf-8")
        self.assertEqual(self._run("build", str(self.root), "nested", "--skip-checks")[0], 0)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run(self, *argv: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue() + err.getvalue()

    def _apply(self, deck: str = "nested") -> tuple[int, str]:
        return self._run("review", str(self.root), f"{deck}.pptx", "--apply")

    def _pages(self, manifest: str = "nested") -> list[dict]:
        return tomllib.loads((self.root / f"{manifest}.toml").read_text(encoding="utf-8"))["pages"]

    def _edit(self, change, deck: str = "nested") -> None:
        path = self.root / f"{deck}.pptx"
        opened = Presentation(str(path))
        change(opened)
        opened.save(str(path))

    @staticmethod
    def _runs(deck, page: int, words: str) -> list:
        return [run for shape in deck.slides[page].shapes if shape.has_text_frame
                for paragraph in shape.text_frame.paragraphs for run in paragraph.runs if run.text == words]

    def _rebuilds_as_edited(self, deck: str = "nested") -> None:
        """取り込んだ後の build は止まらず、直した版と同じ文言で焼ける。"""
        edited = [page.texts() for page in read(self.root / f"{deck}.pptx")]
        code, said = self._run("build", str(self.root), deck, "--skip-checks")
        self.assertEqual(0, code, said)
        self.assertEqual(edited, [page.texts() for page in read(self.root / f"{deck}.pptx")])

    def test_every_shape_of_a_nested_page_carries_the_place_of_its_cell_in_its_name(self) -> None:
        names = [name_tag(shape.name) for shape in Presentation(str(self.root / "nested.pptx")).slides[0].shapes]
        self.assertIn("rows.0.cells.1.panel.rows.0.cells.0", {named.where for named in names if named})

    def test_words_in_a_panel_go_into_the_cell_inside_it(self) -> None:
        self._edit(lambda deck: setattr(self._runs(deck, 0, "なか")[0], "text", "ナカ"))
        code, said = self._apply()
        self.assertEqual(0, code, said)
        cells = self._pages()[0]["rows"][0]["cells"]
        self.assertEqual("ナカ", cells[1]["panel"]["rows"][0]["cells"][0]["card"]["body"])
        self.assertEqual("そと", cells[0]["card"]["body"])
        self.assertNotIn("replace", self._pages()[0])
        self._rebuilds_as_edited()

    def test_the_title_of_the_page_is_not_in_a_cell_and_is_written_where_it_stands_once(self) -> None:
        self._edit(lambda deck: setattr(self._runs(deck, 0, "入れ物の頁")[0], "text", "入れ物の頁 (改)"))
        self.assertEqual(0, self._apply()[0])
        page = self._pages()[0]
        self.assertEqual("入れ物の頁 (改)", page["title"])
        self.assertNotIn("replace", page)
        self._rebuilds_as_edited()

    def test_words_in_a_layer_go_into_the_layer(self) -> None:
        self._edit(lambda deck: setattr(self._runs(deck, 1, "ちゅう")[0], "text", "チュウ"))
        self.assertEqual(0, self._apply()[0])
        cell = self._pages()[1]["rows"][0]["cells"][0]
        self.assertEqual("チュウ", cell["layers"][0]["card"]["body"])
        self.assertEqual("下", cell["card"]["heading"])
        self._rebuilds_as_edited()

    def test_a_layer_that_was_moved_goes_into_its_at_and_its_width(self) -> None:
        def move(deck) -> None:
            for shape in deck.slides[1].shapes:
                named = name_tag(shape.name)
                if named and named.laid_over:
                    shape.left = Emu(shape.left + 300000)
        self._edit(move)
        code, said = self._apply()
        self.assertEqual(0, code, said)
        layer = self._pages()[1]["rows"][0]["cells"][0]["layers"][0]
        self.assertGreater(layer["at"][0], 0.5)
        self.assertEqual(0.1, layer["at"][1])
        self.assertEqual(0.4, layer["width"])
        edited = [(shape.name, shape.left, shape.top) for shape in Presentation(str(self.root / "nested.pptx")).slides[1].shapes]
        self.assertEqual(0, self._run("build", str(self.root), "nested", "--skip-checks")[0])
        self.assertEqual(edited, [(shape.name, shape.left, shape.top)
                                  for shape in Presentation(str(self.root / "nested.pptx")).slides[1].shapes])

    def test_a_layer_that_was_widened_goes_into_its_width(self) -> None:
        def widen(deck) -> None:
            for shape in deck.slides[1].shapes:
                named = name_tag(shape.name)
                if named and named.laid_over:
                    shape.width = Emu(shape.width + 40000)
        self._edit(widen)
        code, said = self._apply()
        self.assertEqual(0, code, said)
        layer = self._pages()[1]["rows"][0]["cells"][0]["layers"][0]
        self.assertEqual([0.5, 0.1], layer["at"])
        self.assertGreater(layer["width"], 0.4)
        self.assertEqual("declare", self._pages()[1]["kind"])

    def test_words_in_a_cell_of_a_table_go_into_the_table_of_its_cell(self) -> None:
        self._edit(lambda deck: self._retable(deck, "ほん", "ホン"))
        code, said = self._apply()
        self.assertEqual(0, code, said)
        table = self._pages()[2]["rows"][0]["cells"][0]["table"]
        self.assertEqual("ホン", table[1][1])
        self.assertEqual("ず", table[2][1]["caption"])
        self._rebuilds_as_edited()

    @staticmethod
    def _retable(deck, old: str, new: str) -> None:
        for shape in deck.slides[2].shapes:
            if shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        for paragraph in cell.text_frame.paragraphs:
                            for run in paragraph.runs:
                                if run.text == old:
                                    run.text = new
                                    return
        raise AssertionError(f"{old!r} is not in a table")

    def test_the_same_words_in_two_cells_are_told_apart_by_where_they_stand(self) -> None:
        self._edit(lambda deck: setattr(self._runs(deck, 3, "同じ")[1], "text", "違う"))
        code, said = self._apply()
        self.assertEqual(0, code, said)
        cells = self._pages()[3]["rows"][0]["cells"]
        self.assertEqual(["同じ", "違う"], [cells[0]["card"]["heading"], cells[1]["card"]["heading"]])
        self.assertNotIn("replace", self._pages()[3])
        self._rebuilds_as_edited()

    def test_a_line_of_a_body_of_several_lines_is_replaced_inside_the_value(self) -> None:
        self._edit(lambda deck: setattr(self._runs(deck, 4, "い")[0], "text", "イ"))
        self.assertEqual(0, self._apply()[0])
        self.assertEqual("あ\nイ\nう", self._pages()[4]["rows"][0]["cells"][0]["card"]["body"])
        self._rebuilds_as_edited()

    def test_a_number_the_declaration_writes_as_a_number_goes_back_as_a_number(self) -> None:
        self._edit(lambda deck: setattr(self._runs(deck, 4, "1200")[0], "text", "1300"))
        self.assertEqual(0, self._apply()[0])
        self.assertEqual(1300, self._pages()[4]["rows"][0]["cells"][0]["card"]["heading"])
        self._rebuilds_as_edited()

    def test_the_numbers_of_a_chart_go_into_its_series(self) -> None:
        def renumber(deck) -> None:
            from pptx.chart.data import CategoryChartData
            data = CategoryChartData()
            data.categories = ["Q1", "Q2"]
            data.add_series("N", (30, 5))
            next(shape for shape in deck.slides[4].shapes if shape.has_chart).chart.replace_data(data)
        self._edit(renumber)
        code, said = self._apply()
        self.assertEqual(0, code, said)
        chart = self._pages()[4]["rows"][0]["cells"][1]["chart"]
        self.assertEqual([30, 5], chart["series"][0]["values"])
        self.assertEqual(["declare"] * 5, [page["kind"] for page in self._pages()])

    def test_a_picture_swapped_goes_into_the_figure_of_its_cell(self) -> None:
        with zipfile.ZipFile(self.root / "nested.pptx") as archive:
            items = {item.filename: archive.read(item) for item in archive.infolist()}
        slide = Presentation(str(self.root / "nested.pptx")).slides[0]
        picture = next(shape for shape in slide.shapes if shape.shape_type == 13)
        items[f"ppt/media/{picture.image.filename or ''}"] = b""
        media = next(name for name in items if name.startswith("ppt/media/"))
        items[media] = (DATA / "wide.png").read_bytes().replace(b"", b"")
        # 絵の中身だけを差し替える (= 同じ縦横比の別の絵)
        items[media] = self._another_picture((DATA / "wide.png").read_bytes())
        with zipfile.ZipFile(self.root / "nested.pptx", "w") as archive:
            for name, data in items.items():
                archive.writestr(name, data)
        code, said = self._apply()
        self.assertEqual(0, code, said)
        figure = self._pages()[0]["rows"][0]["cells"][1]["panel"]["rows"][0]["cells"][1]["figure"]
        self.assertNotEqual("wide.png", figure)
        self.assertTrue((self.root / "assets" / "nested" / figure).is_file())
        self._rebuilds_as_edited()

    @staticmethod
    def _another_picture(original: bytes) -> bytes:
        """The same picture with one byte of its end changed (= the same size and look, another file)."""
        return original + b"\x00"

    def test_what_the_declaration_has_no_word_for_keeps_the_page_as_edited(self) -> None:
        def paint(deck) -> None:
            shape = next(shape for shape in deck.slides[3].shapes if shape.has_text_frame and shape.text_frame.text == "ひとつめ")
            shape.text_frame.paragraphs[0].runs[0].font.color.rgb = RGBColor(0, 0, 255)
        self._edit(paint)
        code, said = self._apply()
        self.assertEqual(0, code, said)
        self.assertEqual("import", self._pages()[3]["kind"])
        self.assertEqual("PowerPoint で整えた頁", self._pages()[3]["why"], "a page with no note says where it came from")
        self.assertEqual(["declare"] * 3 + ["import"] + ["declare"], [page["kind"] for page in self._pages()])

    def test_a_word_painted_red_keeps_the_page_as_edited_with_the_word_on_it(self) -> None:
        """⚠ 赤は、過去の資料の注目マークの色でもある ― 凍らせた版を持ち込む時に、赤い字を消さない。"""
        def paint(deck) -> None:
            self._runs(deck, 3, "ひとつめ")[0].font.color.rgb = RGBColor(0xFF, 0x00, 0x00)
        self._edit(paint)
        code, said = self._apply()
        self.assertEqual(0, code, said)
        self.assertEqual("import", self._pages()[3]["kind"])
        self.assertIn("ひとつめ", [t for page in read(self.root / "nested.pptx") for t in page.texts()])
        self._rebuilds_as_edited()

    def test_a_page_that_a_declared_edit_would_not_bake_as_edited_keeps_the_page_as_edited(self) -> None:
        """⚠ 焼き直しの確かめが効いていることを、箱の中の字だけを広げた頁で見る (= 重ねた部品の外の箱は動かず、割合では言えない)。"""
        def widen(deck) -> None:
            for shape in deck.slides[1].shapes:
                named = name_tag(shape.name)
                if named and named.laid_over and shape.has_text_frame and shape.text_frame.text:
                    shape.width = Emu(shape.width + 40000)
        self._edit(widen)
        self.assertEqual(0, self._apply()[0])
        self.assertEqual("import", self._pages()[1]["kind"])
        self.assertEqual("上の札を下の札に重ねて見せる", self._pages()[1]["why"], "the note was lost with the declaration")


class TheEditsThatGoIntoCells(unittest.TestCase):

    def test_a_number_thousands_apart_goes_back_thousands_apart(self) -> None:
        cell = {"stat": 1234, "unit": "kg"}
        self.assertTrue(placed._write_one(cell, "1,234", "1,300"))
        self.assertEqual(1300, cell["stat"])

    def test_a_number_to_the_places_it_is_written_to_goes_back_with_them(self) -> None:
        cell = {"stat": 12.5}
        self.assertTrue(placed._write_one(cell, "12.5", "13.5"))
        self.assertEqual(13.5, cell["stat"])
        self.assertFalse(placed._write_one({"stat": 12.5}, "12.5", "13.55"))

    def test_words_that_are_not_a_number_in_a_number_place_are_not_taken(self) -> None:
        cell = {"stat": 1234}
        self.assertFalse(placed._write_one(cell, "1,234", "many"))
        self.assertEqual(1234, cell["stat"])

    def test_words_are_looked_for_inside_the_cell_and_not_in_the_cells_in_it(self) -> None:
        cell = {"panel": {"heading": "same", "rows": [{"cells": [{"text": "same"}]}]}}
        self.assertTrue(placed._write_one(cell, "same", "other"))
        self.assertEqual("other", cell["panel"]["heading"])
        self.assertEqual("same", cell["panel"]["rows"][0]["cells"][0]["text"])

    def test_words_that_stand_twice_in_one_cell_are_not_told_apart(self) -> None:
        cell = {"card": {"heading": "same", "body": "same"}}
        self.assertFalse(placed._write_one(cell, "same", "other"))
        self.assertEqual({"card": {"heading": "same", "body": "same"}}, cell)

    def test_a_line_that_stands_twice_in_one_value_is_not_told_apart(self) -> None:
        cell = {"card": {"body": "a\nb\na"}}
        self.assertFalse(placed._write_one(cell, "a", "c"))

    def test_the_cells_of_a_table_that_hold_parts_are_not_searched_for_words(self) -> None:
        cell = {"table": [["h", "v"], ["same", {"figure": "x.png", "caption": "same"}]]}
        self.assertTrue(placed._write_one(cell, "same", "other"))
        self.assertEqual("other", cell["table"][1][0])
        self.assertEqual("same", cell["table"][1][1]["caption"])

    def test_the_shares_of_a_frame_are_written_to_the_fewest_digits_that_give_the_length_back(self) -> None:
        self.assertEqual(0.5, placed._share(500, 1000))
        share = placed._share(3333, 10000)
        self.assertEqual(3333, round(10000 * share))
        self.assertLessEqual(len(str(share)), 8)


def shape(name: str, *, texts=(), box=(0, 0, 100, 100), body="<a/>", blob=b"", chart=()) -> DrawnShape:
    where = name.split(":")[2]
    return DrawnShape(name, where, tuple(texts), box, body, blob, "x.png" if blob else "", chart)


FRAME = shape("pam:card:rows.0.cells.0:1", box=(1000, 2000, 4000, 3000))
OVER = "rows.0.cells.0.layers.0"
LAYERED = {"type": "compose", "kind": "declare", "rows": [{"cells": [
    {"card": {"heading": "under"}, "layers": [{"at": [0.25, 0.1], "width": 0.5, "height": 0.2, "figure": "a.png"}]}]}]}


class ThePlaceOfAnEdit(unittest.TestCase):
    """`place_edit` on shapes made by hand: what it writes into the declaration, and what it will not."""

    def edit(self, old: list, new: list, raw: dict | None = None):
        return placed.place_edit(raw or LAYERED, tuple(old), tuple(new), lambda blob, name: "kept.png")

    def test_shapes_whose_names_differ_are_not_tied_together(self) -> None:
        one = shape("pam:text:rows.0.cells.0:2", texts=["under"])
        other = shape("pam:text:rows.0.cells.0:3", texts=["over"])
        self.assertIsNone(self.edit([one], [other]))
        self.assertIsNone(self.edit([one], [one, other]))

    def test_a_shape_whose_colour_or_line_differs_is_not_taken(self) -> None:
        was = shape("pam:text:rows.0.cells.0:2", texts=["under"])
        self.assertIsNone(self.edit([was], [shape("pam:text:rows.0.cells.0:2", texts=["over"], body="<b/>")]))
        self.assertIsNotNone(self.edit([was], [shape("pam:text:rows.0.cells.0:2", texts=["over"])]))

    def test_a_page_with_no_difference_is_not_taken(self) -> None:
        self.assertIsNone(self.edit([FRAME], [FRAME]))

    def test_only_a_compose_page_is_taken(self) -> None:
        was, now = shape("pam:text:rows.0.cells.0:2", texts=["under"]), shape("pam:text:rows.0.cells.0:2", texts=["over"])
        self.assertIsNone(self.edit([was], [now], {**LAYERED, "type": "flow"}))
        self.assertEqual("over", self.edit([was], [now]).page["rows"][0]["cells"][0]["card"]["heading"])

    def test_a_shape_outside_every_cell_gives_its_words_back_as_loose(self) -> None:
        was, now = shape("pam:title::2", texts=["old"]), shape("pam:title::2", texts=["new"])
        taken = self.edit([was], [now])
        self.assertEqual((("old", "new"),), taken.loose)
        self.assertEqual(LAYERED, taken.page)

    def test_a_shape_that_moved_and_is_not_laid_over_is_not_taken(self) -> None:
        self.assertIsNone(self.edit([FRAME], [shape("pam:card:rows.0.cells.0:1", box=(1100, 2000, 4000, 3000))]))

    def test_a_layer_moved_is_written_as_shares_of_the_frame_under_it(self) -> None:
        was = shape(f"pam:figure:{OVER}:2", box=(2000, 2300, 2000, 600))
        now = shape(f"pam:figure:{OVER}:2", box=(2400, 2600, 2000, 600))
        layer = self.edit([FRAME, was], [FRAME, now]).page["rows"][0]["cells"][0]["layers"][0]
        self.assertEqual([0.35, 0.2], layer["at"])
        self.assertEqual((0.5, 0.2), (layer["width"], layer["height"]))

    def test_a_layer_resized_is_written_as_its_width_and_height(self) -> None:
        was = shape(f"pam:figure:{OVER}:2", box=(2000, 2300, 2000, 600))
        now = shape(f"pam:figure:{OVER}:2", box=(2000, 2300, 3000, 900))
        layer = self.edit([FRAME, was], [FRAME, now]).page["rows"][0]["cells"][0]["layers"][0]
        self.assertEqual([0.25, 0.1], layer["at"])
        self.assertEqual((0.75, 0.3), (layer["width"], layer["height"]))

    def test_a_layer_whose_height_is_its_words_takes_no_height(self) -> None:
        raw = {**LAYERED, "rows": [{"cells": [{"card": {"heading": "under"}, "layers": [{"at": [0.25, 0.1], "card": {"heading": "o"}}]}]}]}
        was = shape(f"pam:card:{OVER}:2", box=(2000, 2300, 1200, 600))
        self.assertIsNone(self.edit([FRAME, was], [FRAME, shape(f"pam:card:{OVER}:2", box=(2000, 2300, 1200, 900))], raw))
        self.assertIsNotNone(self.edit([FRAME, was], [FRAME, shape(f"pam:card:{OVER}:2", box=(2100, 2300, 1200, 600))], raw))

    def test_a_layer_pulled_out_of_the_frame_is_not_taken(self) -> None:
        was = shape(f"pam:figure:{OVER}:2", box=(2000, 2300, 2000, 600))
        self.assertIsNone(self.edit([FRAME, was], [FRAME, shape(f"pam:figure:{OVER}:2", box=(900, 2300, 2000, 600))]))

    def test_a_picture_changed_in_a_cell_with_no_figure_is_not_taken(self) -> None:
        was, now = shape("pam:card:rows.0.cells.0:2", blob=b"1"), shape("pam:card:rows.0.cells.0:2", blob=b"2")
        self.assertIsNone(self.edit([was], [now]))
        self.assertEqual("kept.png", self.edit([shape(f"pam:figure:{OVER}:2", blob=b"1")],
                                               [shape(f"pam:figure:{OVER}:2", blob=b"2")]).page["rows"][0]["cells"][0]["layers"][0]["figure"])


    def test_a_chart_is_taken_only_when_its_numbers_alone_changed(self) -> None:
        raw = {"type": "compose", "kind": "declare", "rows": [{"cells": [
            {"chart": {"kind": "column", "categories": ["Q1", "Q2"], "series": [{"name": "N", "values": [3, 5]}]}}]}]}
        series = lambda cats, values, title="": ((("N", cats, values, (), (), ()),), (title,))  # noqa: E731
        was = shape("pam:chart:rows.0.cells.0:2", chart=series(("Q1", "Q2"), ("3", "5")))
        taken = self.edit([was], [shape("pam:chart:rows.0.cells.0:2", chart=series(("Q1", "Q2"), ("30", "5.5")))], raw)
        self.assertEqual([30, 5.5], taken.page["rows"][0]["cells"][0]["chart"]["series"][0]["values"])
        for changed in (series(("Q1", "Q3"), ("3", "5")), series(("Q1", "Q2"), ("3", "5"), "A title")):
            self.assertIsNone(self.edit([was], [shape("pam:chart:rows.0.cells.0:2", chart=changed)], raw))
        self.assertIsNone(self.edit([was], [shape("pam:chart:rows.0.cells.0:2", chart=series(("Q1", "Q2"), ("x", "5")))], raw))


class ATypeWrittenInACell(unittest.TestCase):
    """型をマスに書いた物の中で描いた図形は、全部、書いた人が宣言した所 (= 外のマスの道) を持つ。"""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = create(Path(self.tmp.name) / "project")
        (self.root / "inside.toml").write_text(FLOW_IN_A_CELL, encoding="utf-8")
        self.assertEqual(0, self._run("build", str(self.root), "inside", "--skip-checks")[0])

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            return main(list(argv)), out.getvalue()

    def _runs(self, deck, words: str) -> list:
        return [run for shape in deck.slides[0].shapes if shape.has_text_frame
                for paragraph in shape.text_frame.paragraphs for run in paragraph.runs if run.text == words]

    def test_every_shape_it_draws_is_named_at_the_cell_it_was_written_in(self) -> None:
        names = [name_tag(shape.name) for shape in Presentation(str(self.root / "inside.pptx")).slides[0].shapes]
        wheres = {named.where for named in names if named and named.where}
        self.assertEqual({"rows.0.cells.0", "rows.0.cells.1"}, wheres)
        flowing = [named for named in names if named and named.where == "rows.0.cells.1"]
        self.assertGreaterEqual(len(flowing), 8)

    def test_a_word_of_a_node_goes_into_the_cell_of_the_flow_and_not_into_another_cell(self) -> None:
        path = self.root / "inside.pptx"
        deck = Presentation(str(path))
        self._runs(deck, "三つ")[0].text = "四つ"
        deck.save(str(path))
        code, said = self._run("review", str(self.root), "inside.pptx", "--apply")
        self.assertEqual(0, code, said)
        cells = tomllib.loads((self.root / "inside.toml").read_text(encoding="utf-8"))["pages"][0]["rows"][0]["cells"]
        self.assertEqual(["同じ", "そと"], [cells[0]["card"]["heading"], cells[0]["card"]["body"]])
        self.assertIn(["同じ", "四つ"], cells[1]["flow"]["stages"][0]["nodes"])

    def test_the_same_word_in_the_cell_beside_is_not_taken_for_the_one_in_the_node(self) -> None:
        path = self.root / "inside.pptx"
        deck = Presentation(str(path))
        self._runs(deck, "同じ")[1].text = "違う"
        deck.save(str(path))
        code, said = self._run("review", str(self.root), "inside.pptx", "--apply")
        self.assertEqual(0, code, said)
        cells = tomllib.loads((self.root / "inside.toml").read_text(encoding="utf-8"))["pages"][0]["rows"][0]["cells"]
        self.assertEqual("同じ", cells[0]["card"]["heading"])
        self.assertEqual("違う", cells[1]["flow"]["stages"][0]["nodes"][0][0])


    def _edited_node(self) -> None:
        path = self.root / "inside.pptx"
        deck = Presentation(str(path))
        self._runs(deck, "三つ")[0].text = "四つ"
        deck.save(str(path))

    def test_a_page_the_manifest_cannot_bake_is_kept_as_edited(self) -> None:
        """宣言が焼けない (= 頁の止める文) 時は、どの頁が悪いか分からないので、戻した頁を全部、人が整えた版を正にする。"""
        self._edited_node()
        real = applying.build
        calls = []

        def stops_once(workspace, manifest):
            calls.append(manifest.out)
            if len(calls) == 1:
                raise ManifestError("page 1 of the manifest: a stop")
            return real(workspace, manifest)

        with mock.patch.object(applying, "build", side_effect=stops_once):
            code, said = self._run("review", str(self.root), "inside.pptx", "--apply")
        self.assertEqual(0, code, said)
        self.assertEqual("import", tomllib.loads((self.root / "inside.toml").read_text(encoding="utf-8"))["pages"][0]["kind"])

    def test_a_fault_of_the_tool_while_baking_is_not_read_as_a_page_that_cannot_be_said(self) -> None:
        self._edited_node()
        before = (self.root / "inside.toml").read_bytes()
        real, calls = applying.build, []

        def faults_once(workspace, manifest):
            calls.append(manifest.out)
            if len(calls) == 1:
                raise RuntimeError("a fault")
            return real(workspace, manifest)

        with mock.patch.object(applying, "build", side_effect=faults_once):
            code, said = self._run("review", str(self.root), "inside.pptx", "--apply")
        self.assertNotEqual(0, code, said)
        self.assertEqual(before, (self.root / "inside.toml").read_bytes())


class APartNamedInACell(unittest.TestCase):
    """部品を名指したマス: 図形の道は部品を展開した後の木の道で、manifest の生の宣言とずれる ― 別の所へ書かない。"""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = create(Path(self.tmp.name) / "project")
        (self.root / "recipes.toml").write_text(PARTS, encoding="utf-8")
        (self.root / "part.toml").write_text(PART_PAGE, encoding="utf-8")
        self.assertEqual(0, self._run("build", str(self.root), "part", "--skip-checks")[0])

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _run(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            return main(list(argv)), out.getvalue()

    def test_a_word_the_part_draws_is_not_written_into_another_cell_that_stands_where_its_path_leads(self) -> None:
        path = self.root / "part.pptx"
        deck = Presentation(str(path))
        run = next(run for shape in deck.slides[0].shapes if shape.has_text_frame
                   for paragraph in shape.text_frame.paragraphs for run in paragraph.runs if run.text == "ほとんど")
        run.text = "ほぼ全部"
        deck.save(str(path))
        code, said = self._run("review", str(self.root), "part.pptx", "--apply")
        self.assertEqual(0, code, said)
        page = tomllib.loads((self.root / "part.toml").read_text(encoding="utf-8"))["pages"][0]
        self.assertEqual("98%", page["rows"][0]["cells"][1]["card"]["heading"])
        edited = [shape.text_frame.text for shape in Presentation(str(path)).slides[0].shapes if shape.has_text_frame]
        self.assertEqual(0, self._run("build", str(self.root), "part", "--skip-checks")[0])
        built = [shape.text_frame.text for shape in Presentation(str(path)).slides[0].shapes if shape.has_text_frame]
        self.assertEqual(edited, built)

    def test_the_word_a_part_is_filled_with_is_written_where_the_manifest_has_it(self) -> None:
        path = self.root / "part.pptx"
        deck = Presentation(str(path))
        run = next(run for shape in deck.slides[0].shapes if shape.has_text_frame
                   for paragraph in shape.text_frame.paragraphs for run in paragraph.runs if run.text == "ほとんど")
        run.text = "ほぼ全部"
        deck.save(str(path))
        self.assertEqual(0, self._run("review", str(self.root), "part.pptx", "--apply")[0])
        page = tomllib.loads((self.root / "part.toml").read_text(encoding="utf-8"))["pages"][0]
        self.assertEqual("ほぼ全部", page["rows"][0]["cells"][0]["fill"]["meaning"])


    def test_a_write_that_landed_in_another_cell_is_not_kept_because_the_page_is_baked_again(self) -> None:
        """⚠ 道がずれて別のマスに書けてしまった時の網 (= 焼き直しで直した版と合わなければ、頁は人が整えた版を正にする)。"""
        path = self.root / "part.pptx"
        deck = Presentation(str(path))
        run = next(run for shape in deck.slides[0].shapes if shape.has_text_frame
                   for paragraph in shape.text_frame.paragraphs for run in paragraph.runs if run.text == "ほとんど")
        run.text = "ほぼ全部"
        deck.save(str(path))

        def wrongly(raw, old, new, keep):
            page = copy.deepcopy(raw)
            page["rows"][0]["cells"][1]["card"]["heading"] = "ほぼ全部"
            return placed.Placed(page, "words", ())

        with mock.patch.object(applying, "place_edit", side_effect=wrongly):
            code, said = self._run("review", str(self.root), "part.pptx", "--apply")
        self.assertEqual(0, code, said)
        page = tomllib.loads((self.root / "part.toml").read_text(encoding="utf-8"))["pages"][0]
        self.assertEqual("import", page["kind"])
        self.assertIn("cannot say all of the edit", said)


class AFlowPageIsTakenInAsBefore(unittest.TestCase):
    """型で書いた頁では、`where` は展開した後の木の道で、書いた人の宣言と対応しない ― 頁の単位で探す今の振る舞いのまま。"""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = create(Path(self.tmp.name) / "project")
        shutil.copy(DATA / "wide.png", self.root / "assets" / "wide.png")
        (self.root / "flow.toml").write_text(FLOW, encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            self.assertEqual(0, main(["build", str(self.root), "flow", "--skip-checks"]), out.getvalue())

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_a_word_of_a_flow_goes_into_the_declaration_where_it_stands_once(self) -> None:
        path = self.root / "flow.pptx"
        deck = Presentation(str(path))
        next(run for shape in deck.slides[0].shapes if shape.has_text_frame for paragraph in shape.text_frame.paragraphs
             for run in paragraph.runs if run.text == "三つの大きさ").text = "四つの大きさ"
        deck.save(str(path))
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = main(["review", str(self.root), "flow.pptx", "--apply"])
        self.assertEqual(0, code, out.getvalue())
        page = tomllib.loads((self.root / "flow.toml").read_text(encoding="utf-8"))["pages"][0]
        self.assertEqual("declare", page["kind"])
        self.assertIn(["測る", "四つの大きさ"], page["stages"][0]["nodes"])

    def test_a_word_that_stands_twice_on_a_flow_is_stopped_as_before(self) -> None:
        (self.root / "twice.toml").write_text(FLOW_TWICE.replace('out = "flow.pptx"', 'out = "twice.pptx"'), encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            self.assertEqual(0, main(["build", str(self.root), "twice", "--skip-checks"]), out.getvalue())
        path = self.root / "twice.pptx"
        deck = Presentation(str(path))
        runs = [run for shape in deck.slides[0].shapes if shape.has_text_frame for paragraph in shape.text_frame.paragraphs
                for run in paragraph.runs if run.text == "測る"]
        runs[1].text = "計る"
        deck.save(str(path))
        before = (self.root / "twice.toml").read_bytes()
        with redirect_stdout(out), redirect_stderr(out):
            code = main(["review", str(self.root), "twice.pptx", "--apply"])
        self.assertEqual(1, code, out.getvalue())
        self.assertIn("nothing was written", out.getvalue())
        self.assertEqual(before, (self.root / "twice.toml").read_bytes())


if __name__ == "__main__":
    unittest.main()
