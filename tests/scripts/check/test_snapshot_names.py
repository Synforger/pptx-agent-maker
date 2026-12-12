"""`snapshot.py --same-but-names`: a page whose shapes differ in their names alone is the same page, and nothing else is let through.

⚠ **名前を足す・直す変更は、頁の図形の名前だけを動かすと言って入れる。**その言葉を機械で確かめる口が、名前の属性を
落とした後は 1 byte も違わないことを見る。落とすのは図形の名前だけで、並び順・位置・文・番号 (`id`)・図形の外の名前は
落とさない。ここでは、名前だけが違う頁・並びも違う頁・位置が違う頁・番号が違う頁・図形の外の名前が違う頁を、わざと作って
渡す。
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
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld name="A page"><p:spTree>'
        '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>')
TAIL = "</p:spTree></p:cSld></p:sld>"


def shape(number: int, name: str, left: int = 0, words: str = "a") -> str:
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{number}" name="{name}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{left}" y="0"/><a:ext cx="100" cy="100"/></a:xfrm></p:spPr>'
            f"<p:txBody><a:p><a:r><a:t>{words}</a:t></a:r></a:p></p:txBody></p:sp>")


def page(*shapes: str) -> str:
    return HEAD + "".join(shapes) + TAIL


class TheComparisonThatLeavesNamesOut(unittest.TestCase):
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

    def differences(self, kept: str, baked: str, **ways) -> list[str]:
        before, after = self.snapshots(kept, baked)
        return snapshot.differences(before, after, **ways)

    def test_a_page_whose_shapes_differ_in_their_names_alone_is_not_a_difference(self) -> None:
        kept = page(shape(2, "TextBox 1"), shape(3, "Rectangle 2", 200))
        baked = page(shape(2, "pam:text:rows.0.cells.0:2"), shape(3, "pam:card:rows.0.cells.1:3", 200))
        self.assertEqual(1, len(self.differences(kept, baked)))
        tolerated: list[str] = []
        before, after = self.snapshots(kept, baked)
        self.assertEqual([], snapshot.differences(before, after, ignoring_names=True, tolerated=tolerated))
        self.assertEqual(["types/page-01.xml"], tolerated)

    def test_the_order_of_the_shapes_is_not_left_out(self) -> None:
        a, b = shape(2, "a", 0, "one"), shape(3, "b", 200, "two")
        self.assertEqual(1, len(self.differences(page(a, b), page(b, a), ignoring_names=True)))

    def test_a_shape_that_moved_or_whose_words_changed_is_a_difference(self) -> None:
        kept = page(shape(2, "TextBox 1"))
        self.assertEqual(1, len(self.differences(kept, page(shape(2, "pam:text::2", left=5)), ignoring_names=True)))
        self.assertEqual(1, len(self.differences(kept, page(shape(2, "pam:text::2", words="b")), ignoring_names=True)))

    def test_the_number_of_a_shape_is_not_left_out(self) -> None:
        self.assertEqual(1, len(self.differences(page(shape(2, "a")), page(shape(7, "a")), ignoring_names=True)))

    def test_a_name_that_is_not_the_name_of_a_shape_is_not_left_out(self) -> None:
        kept = page(shape(2, "a"))
        self.assertEqual(1, len(self.differences(kept, kept.replace('<p:cSld name="A page">', '<p:cSld name="Other">'),
                                                 ignoring_names=True)))

    def test_a_file_that_is_not_a_page_stays_a_difference(self) -> None:
        before, after = self.snapshots(page(shape(2, "a")), page(shape(2, "a")))
        (before / "types" / "chart1.xml").write_text('<c name="a"/>', encoding="utf-8")
        (after / "types" / "chart1.xml").write_text('<c name="b"/>', encoding="utf-8")
        self.assertEqual(1, len(snapshot.differences(before, after, ignoring_names=True)))

    def test_the_two_ways_of_comparing_are_not_given_together(self) -> None:
        with self.assertRaises(SystemExit):
            snapshot.main(["--check", "--same-shapes", "--same-but-names"])
        with self.assertRaises(SystemExit):
            snapshot.main(["--same-but-names"])


if __name__ == "__main__":
    unittest.main()
