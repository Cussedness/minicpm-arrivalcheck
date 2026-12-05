"""Regressions for tables nested within full pages and merged non-item footers."""
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

from read_note import caption_polarity, ink_box, recover_page_table, recover_small_caption, resolve_columns, sku_value
from table_grid import camera_grids, page_grids


def draw_table(pen, xs, ys):
    for x in xs:
        pen.line((x, ys[0], x, ys[-1]), fill=145, width=1)
    for y in ys:
        pen.line((xs[0], y, xs[-1], y), fill=145, width=1)


class EmbeddedTables(unittest.TestCase):
    def test_local_bounds_stop_at_merged_footer(self):
        page = Image.new("L", (650, 820), 252)
        pen = ImageDraw.Draw(page)
        pen.rectangle((56, 70, 594, 700), outline=110)
        xs, ys = [152, 238, 321, 428, 518], [273, 299, 384, 443]
        draw_table(pen, xs, ys)
        draw_table(pen, [152, 321, 518], [443, 465, 494])
        pen.line((152, 527, 518, 527), fill=150)
        self.assertEqual(page_grids(page), [(xs, ys)])

    def test_two_separate_item_tables_need_document_context(self):
        page = Image.new("L", (650, 820), 252)
        pen = ImageDraw.Draw(page)
        xs = [110, 235, 344, 470]
        draw_table(pen, xs, [122, 150, 201])
        draw_table(pen, xs, [451, 485, 553])
        def captions(model, view, grid, trace):
            return [{"label": label, "box": [a, grid[1][0], b, grid[1][1]]}
                    for label, a, b in zip(["商品编码", "单位", "实送数量"], grid[0], grid[0][1:])]
        result = {"trace": [], "items": []}
        with patch("read_note.read_captions", side_effect=captions):
            recover_page_table(None, page, result)
        self.assertEqual(result["read_error"], "multiple_tables")
        self.assertEqual(result["items"], [])
        self.assertNotIn("column_map", result)

    def test_shaded_captions_adjoin_data_but_a_separate_banner_does_not(self):
        page = Image.new("L", (500, 400), 248)
        pen = ImageDraw.Draw(page)
        xs = [68, 177, 281, 419]
        draw_table(pen, xs, [166, 199, 232])
        pen.rectangle((68, 116, 419, 132), fill=65)
        pen.rectangle((68, 140, 419, 165), fill=65)
        for x, name in zip(xs, ["SKU", "Unit", "Qty"]):
            pen.text((x + 12, 146), name, fill=245)
        [(columns, rows)] = page_grids(page)
        self.assertEqual(columns, xs)
        self.assertEqual((rows[0], rows[2:]), (140, [199, 232]))
        self.assertLessEqual(abs(rows[1] - 166), 2)
        self.assertGreater(caption_polarity(page.crop((70, 141, 175, 164))).getpixel((1, 1)), 230)
        pen.rectangle((68, 140, 419, 165), fill=248)
        self.assertEqual(page_grids(page), [(xs, [166, 199, 232])])

    def test_camera_table_can_have_gradually_converging_dividers(self):
        page = Image.new("L", (640, 500), 180)
        pen = ImageDraw.Draw(page)
        xs, ys = [120, 228, 342, 458, 518], [180, 209, 248, 291]
        shifts = [-5, -2, 0, 2, 5]
        for x, shift in zip(xs, shifts):
            pen.line((x, ys[0], x + shift, ys[-1]), fill=134, width=1)
        for y in ys:
            advance = (y - ys[0]) / (ys[-1] - ys[0])
            pen.line((round(xs[0] - 5*advance), y, round(xs[-1] + 5*advance), y), fill=133, width=1)
        grids = camera_grids(page)
        self.assertEqual(len(grids), 1)
        columns, rows = grids[0]
        self.assertEqual(rows, ys)
        self.assertEqual(len(columns), len(xs))
        self.assertTrue(all(abs(got - want) <= 5 for got, want in zip(columns, xs)))

    def test_ordered_amount_is_distinct_from_actual_stock_received(self):
        self.assertEqual(resolve_columns(["商品编码", "采购数量", "实际入库数量", "计量单位"]),
                         {"sku": 1, "qty": 3, "unit": 4})
        self.assertIsNone(resolve_columns(["商品编码", "采购数量", "计量单位"]))
        self.assertIsNone(resolve_columns(["商品编码", "实收数量", "发货数量", "计量单位"]))

    def test_missing_unit_prefills_only_an_explicit_received_column_in_review(self):
        headings = ["物料编码", "订单数量", "实收数量"]
        self.assertIsNone(resolve_columns(headings))
        self.assertEqual(resolve_columns(headings, allow_missing_unit=True), {"sku": 1, "unit": None, "qty": 3})
        for pair in (["货号", "数量"], ["货号", "订单数量"], ["货号", "实收数量", "发货数量"]):
            self.assertIsNone(resolve_columns(pair, allow_missing_unit=True))
        self.assertEqual(resolve_columns(["货号", "品牌", "单位", "数量", "单价(元)", "金额(元)"])["qty"], 4)

    def test_wrapped_code_suffix_and_multiple_codes(self):
        self.assertEqual(sku_value("AB-0198\n2g"), "AB-01982G")
        self.assertIsNone(sku_value("AB-0198\nCD-0199"))
        self.assertIsNone(sku_value("AB-0198 25"))

    def test_blank_and_single_speck_are_distinct_from_a_sparse_glyph(self):
        cell = Image.new("L", (110, 140), 245)
        self.assertIsNone(ink_box(cell, 245))
        pen = ImageDraw.Draw(cell)
        pen.point((94, 5), fill=94)
        self.assertIsNone(ink_box(cell, 245))
        pen.line((94, 5, 94, 17), fill=110, width=2)
        self.assertIsNotNone(ink_box(cell, 245))

    def test_caption_disagreement_does_not_invent_a_code_column(self):
        class Reader:
            def __init__(self, outputs):
                self.outputs = iter(outputs)

            def read(self, image, prompt, step, trace):
                value = next(self.outputs)
                trace.append({"step": step, "raw": value})
                return value

        page = Image.new("L", (120, 50), 255)
        ImageDraw.Draw(page).rectangle((10, 9, 18, 18), fill=88)
        for outputs, want in ((["商品编码", "商品编号"], "商品信息"),
                              (["商品编码", "商品编码"], "商品编码")):
            headers = [{"label": "商品信息", "box": [2, 3, 39, 25]},
                       {"label": "单位", "box": [39, 3, 75, 25]},
                       {"label": "实收数量", "box": [75, 3, 119, 25]}]
            recover_small_caption(Reader(outputs), page, headers, [])
            self.assertEqual(headers[0]["label"], want)


if __name__ == "__main__":
    unittest.main()
