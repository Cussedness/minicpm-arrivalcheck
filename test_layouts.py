"""Regressions for moved, competing and faintly ruled delivery columns."""
from itertools import permutations
import unittest

from PIL import Image, ImageDraw

from read_note import code_value, resolve_columns, ruled_grid


class ColumnResolution(unittest.TestCase):
    def test_quantity_comes_from_its_caption_at_every_position(self):
        for labels in permutations(["商品编码","单位","送货数量","订购数量","备注"]):
            with self.subTest(labels=labels):
                self.assertEqual(resolve_columns(labels), {"sku":labels.index("商品编码")+1,
                                 "unit":labels.index("单位")+1, "qty":labels.index("送货数量")+1})

    def test_empty_or_competing_captions_need_review(self):
        for labels in (["货号","单位","订购数量"], ["货号","单位","数量","订购数量"],
                       ["货号","单位","送货数量","实发数量"], ["货号","单位","送货数量",""],
                       ["商品编码","货号","单位","送货数量"], ["货号","数量","单价"],
                       ["货号","单位","数量","箱数"], ["货号","单位","数量","数量"],
                       ["货号","单位","数量","不明栏"]):
            with self.subTest(labels=labels):
                self.assertIsNone(resolve_columns(labels))

    def test_price_is_separate_from_a_single_quantity(self):
        self.assertEqual(resolve_columns(["商品货号","商品名称/规格","单位","数量","单价","金额"]),
                         {"sku":1,"unit":3,"qty":4})

    def test_string_sku_preserves_leading_zeroes_and_header_prefix_checks(self):
        self.assertEqual(code_value("007191"), "007191")
        self.assertEqual(code_value("H-001"), "H-001")
        self.assertIsNone(code_value("007191","PO"))
        self.assertIsNone(code_value("###"))

    def test_faint_divider_and_tall_description_do_not_merge_line_items(self):
        img = Image.new("L",(360,180),255)
        pen = ImageDraw.Draw(img)
        xs, ys = [12,113,193,263,347], [12,33,70,165]
        for x in xs:
            pen.line((x,ys[0],x,ys[-1]),fill=105)
        for y in ys:
            pen.line((xs[0],y,xs[-1],y),fill=185 if y==70 else 105)
        self.assertEqual(ruled_grid(img),(xs,ys))


if __name__ == "__main__":
    unittest.main()
