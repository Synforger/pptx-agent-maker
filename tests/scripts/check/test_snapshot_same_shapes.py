"""`snapshot.py --same-shapes`: a page that draws the same shapes in another order is the same page, unless shapes that lie over each other swap.

⚠ **並び順だけの違いを通す口は、通してはいけない違いを通すと、型の作り直しが見た目を変えても緑になる。**重ならない図形
どうしの並び順は見た目に効かないが、重なる 2 つの上下が入れ替われば隠れる側が変わる。ここでは、同じ頁・並びだけ違う頁・
重なる 2 つが入れ替わった頁・図形が変わった頁・絵の指しの番号だけが違う頁を、わざと作って渡す。
"""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def _tool(name: str):
    """One of the scripts under scripts/check/ (= not importable as a package)."""
    spec = importlib.util.spec_from_file_location(f"check_{name}", REPO / "scripts" / "check" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


snapshot = _tool("snapshot")

HEAD = ('<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><p:cSld><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>')
TAIL = "</p:spTree></p:cSld></p:sld>"


def shape(number: int, left: int, top: int, width: int, height: int, words: str = "") -> str:
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{number}" name="Shape {number}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{left}" y="{top}"/><a:ext cx="{width}" cy="{height}"/></a:xfrm></p:spPr>'
            f"<p:txBody><a:p><a:r><a:t>{words}</a:t></a:r></a:p></p:txBody></p:sp>")


def picture(number: int, rid: str, left: int = 0) -> str:
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="{number}" name="Picture {number}"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="{rid}"/></p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{left}" y="0"/><a:ext cx="10" cy="10"/></a:xfrm></p:spPr></p:pic>')


def page(*shapes: str) -> str:
    return HEAD + "".join(shapes) + TAIL


class APageThatDrawsTheSameShapes(unittest.TestCase):
    def test_the_same_page_is_the_same(self) -> None:
        one = page(shape(2, 0, 0, 100, 100, "a"), shape(3, 200, 0, 100, 100, "b"))
        self.assertTrue(snapshot.same_shapes(one, one))

    def test_the_numbers_and_names_of_shapes_are_not_compared(self) -> None:
        kept = page(shape(2, 0, 0, 100, 100, "a"), shape(3, 200, 0, 100, 100, "b"))
        baked = page(shape(7, 0, 0, 100, 100, "a"), shape(9, 200, 0, 100, 100, "b"))
        self.assertTrue(snapshot.same_shapes(kept, baked))

    def test_shapes_that_do_not_lie_over_each_other_may_come_in_another_order(self) -> None:
        kept = page(shape(2, 0, 0, 100, 100, "a"), shape(3, 200, 0, 100, 100, "b"), shape(4, 400, 0, 100, 100, "c"))
        baked = page(shape(2, 400, 0, 100, 100, "c"), shape(3, 0, 0, 100, 100, "a"), shape(4, 200, 0, 100, 100, "b"))
        self.assertTrue(snapshot.same_shapes(kept, baked))

    def test_two_shapes_that_lie_over_each_other_may_not_swap(self) -> None:
        under, over = shape(2, 0, 0, 100, 100, "under"), shape(3, 50, 50, 100, 100, "over")
        self.assertTrue(snapshot.same_shapes(page(under, over), page(under, over)))
        self.assertFalse(snapshot.same_shapes(page(under, over), page(over, under)))

    def test_shapes_that_only_touch_are_not_over_each_other(self) -> None:
        left, right = shape(2, 0, 0, 100, 100, "left"), shape(3, 100, 0, 100, 100, "right")
        self.assertTrue(snapshot.same_shapes(page(left, right), page(right, left)))

    def test_a_line_through_a_shape_is_over_it(self) -> None:
        box, line = shape(2, 0, 0, 100, 100, "box"), shape(3, 50, 0, 0, 100, "")
        self.assertFalse(snapshot.same_shapes(page(box, line), page(line, box)))

    def test_a_shape_with_no_place_of_its_own_may_lie_over_any_so_it_stays_where_it_was(self) -> None:
        holder = ('<p:sp><p:nvSpPr><p:cNvPr id="9" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>'
                  "<p:spPr/></p:sp>")
        box = shape(2, 0, 0, 100, 100, "a")
        self.assertTrue(snapshot.same_shapes(page(holder, box), page(holder, box)))
        self.assertFalse(snapshot.same_shapes(page(holder, box), page(box, holder)))

    def test_a_shape_that_moved_or_changed_is_not_the_same(self) -> None:
        kept = page(shape(2, 0, 0, 100, 100, "a"))
        self.assertFalse(snapshot.same_shapes(kept, page(shape(2, 1, 0, 100, 100, "a"))))
        self.assertFalse(snapshot.same_shapes(kept, page(shape(2, 0, 0, 100, 100, "b"))))
        self.assertFalse(snapshot.same_shapes(kept, page(shape(2, 0, 0, 100, 100, "a"), shape(3, 200, 0, 5, 5, "c"))))

    def test_a_picture_is_read_by_the_file_its_id_points_at(self) -> None:
        kept_rels = '<Relationships><Relationship Id="rId2" Type="image" Target="../media/one.png"/><Relationship Id="rId3" Type="image" Target="../media/two.png"/></Relationships>'
        baked_rels = '<Relationships><Relationship Id="rId2" Type="image" Target="../media/two.png"/><Relationship Id="rId3" Type="image" Target="../media/one.png"/></Relationships>'
        kept = page(picture(2, "rId2", 0), picture(3, "rId3", 500))
        baked = page(picture(2, "rId3", 0), picture(3, "rId2", 500))
        self.assertTrue(snapshot.same_shapes(kept, baked, kept_rels, baked_rels))
        self.assertFalse(snapshot.same_shapes(kept, baked, kept_rels, kept_rels))

    def test_what_is_not_a_shape_of_the_page_is_compared_as_it_is(self) -> None:
        one = page(shape(2, 0, 0, 100, 100, "a"))
        self.assertFalse(snapshot.same_shapes(one, one.replace("<p:cSld>", '<p:cSld name="Other">')))


class TheComparisonOfTwoSnapshots(unittest.TestCase):
    def snapshots(self, kept: str, baked: str):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        roots = []
        for name, text in (("kept", kept), ("baked", baked)):
            root = Path(scratch.name) / name
            (root / "types").mkdir(parents=True)
            (root / "types" / "page-01.xml").write_text(text, encoding="utf-8")
            roots.append(root)
        return roots

    def test_a_page_in_another_order_is_a_difference_unless_the_order_is_ignored(self) -> None:
        a, b = shape(2, 0, 0, 100, 100, "a"), shape(3, 200, 0, 100, 100, "b")
        kept, baked = self.snapshots(page(a, b), page(b, a))
        self.assertEqual(1, len(snapshot.differences(kept, baked)))
        tolerated: list[str] = []
        self.assertEqual([], snapshot.differences(kept, baked, ignoring_order=True, tolerated=tolerated))
        self.assertEqual(["types/page-01.xml"], tolerated)

    def test_a_page_whose_overlapping_shapes_swapped_stays_a_difference(self) -> None:
        a, b = shape(2, 0, 0, 100, 100, "a"), shape(3, 50, 50, 100, 100, "b")
        kept, baked = self.snapshots(page(a, b), page(b, a))
        self.assertEqual(1, len(snapshot.differences(kept, baked, ignoring_order=True)))

    def test_a_file_that_is_not_a_page_stays_a_difference(self) -> None:
        kept, baked = self.snapshots(page(shape(2, 0, 0, 1, 1)), page(shape(2, 0, 0, 1, 1)))
        (kept / "types" / "chart1.xml").write_text("<a/>", encoding="utf-8")
        (baked / "types" / "chart1.xml").write_text("<b/>", encoding="utf-8")
        self.assertEqual(1, len(snapshot.differences(kept, baked, ignoring_order=True)))


if __name__ == "__main__":
    unittest.main()
