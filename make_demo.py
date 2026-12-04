"""Generate original, fictitious delivery notes. Only the evaluator reads expected.json."""
import json
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parent / "demo"
PAPER = ("P-120", "再生打印纸", "包", 12)
TAPE = ("T-044", "纸胶带", "卷", 24)
LABEL = ("L-303", "自粘标签", "盒", 6)
PEN = ("B-207", "蓝色签字笔", "支", 36)
FOLDER = ("F-312", "档案夹", "个", 15)


def font(size, bold=False):
    local = "msyhbd.ttc" if bold else "msyh.ttc"
    candidates = [
        os.environ.get("DEMO_CJK_FONT"),
        str(Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / local),
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    raise RuntimeError("Set DEMO_CJK_FONT to a local Chinese font path.")


def draw_note(order, number, lines, style=0, mask=None):
    width, height = 960, 630
    sheet = Image.new("RGB", (width, height), (255, 255, 252) if style == 0 else "white")
    pen = ImageDraw.Draw(sheet)
    accent = ("#195352", "#3c4a62", "#804b30")[style % 3]
    ink = "#17232a"
    left = 48 + 12 * (style % 2)
    right = 908
    pen.rectangle((left, 45, left + 7, 115), fill=accent)
    pen.text((left + 26, 42), "送货单", font=font(45, True), fill=ink)
    pen.text((left + 28, 108), "文具耗材  /  到货交接", font=font(20), fill=accent)
    pen.text((570, 53), "送货单号   " + number, font=font(26, True), fill=ink)
    pen.text((570, 99), "采购单号   " + order, font=font(26), fill=ink)
    y = 195 + 9 * style
    row_height = 69
    xs = [left, 267, 560, 705, right]
    bottom = y + (len(lines) + 1) * row_height
    pen.rectangle((left, y, right, y + row_height), fill="#e4eae9")
    for x in xs:
        pen.line((x, y, x, bottom), fill="#47575a", width=2)
    for i in range(len(lines) + 2):
        line_y = y + i * row_height
        pen.line((left, line_y, right, line_y), fill="#47575a", width=2)
    for x, column in zip(xs, ("商品编码", "品名", "单位", "实送数量")):
        pen.text((x + 21, y + 16), column, font=font(24, True), fill=ink)
    for i, items in enumerate(lines):
        top = y + (i + 1) * row_height
        for x, value in zip(xs, items):
            pen.text((x + 21, top + 14), str(value), font=font(29), fill=ink)
        if mask == i:
            pen.rectangle((xs[-2] + 7, top + 5, right - 8, top + row_height - 6), fill="#adb0af")
            for k in range(12):
                xpos = xs[-2] + 8 + k * 14
                pen.line((xpos, top+6, xpos+13, top+row_height-7), fill="#b6b9b8", width=2)
    pen.line((left, 541, right, 541), fill="#bdc8c6", width=1)
    pen.text((left, 561), "签收联   ·   以实物核对数量", font=font(21), fill=accent)
    pen.text((687, 570), "虚构演示样张", font=font(18), fill="#657270")
    return sheet


def main():
    photos = ROOT / "photos"
    photos.mkdir(parents=True, exist_ok=True)
    orders, expected = {}, {}

    def case(file, po, dn, ordered, sent, status, issues=(), style=0, mask=None, effect=None):
        po, dn = f"PO-{po}", f"DN-{dn}"
        if ordered:
            orders[po] = [{"sku": s, "name": n, "unit": u, "qty": q} for s, n, u, q in ordered]
        note = draw_note(po, dn, sent, style, mask)
        if effect == "grayscale":
            note = ImageOps.grayscale(note).convert("RGB")
        elif effect == "sideways":
            note = note.transpose(Image.Transpose.ROTATE_90)
        elif effect == "tilt":
            note = note.rotate(1.4, resample=Image.Resampling.BICUBIC, expand=False, fillcolor="white")
        elif effect == "shadow":
            mask_img = Image.new("L", (note.width, 1))
            mask_img.putdata([int(35 * (1 + math.cos(x / note.width * math.pi))) for x in range(note.width)])
            note = Image.composite(Image.new("RGB", note.size, "#5a6165"), note, mask_img.resize(note.size))
        note.save(photos / file)
        expected[file] = {"state": status, "issues": sorted(issues), "dn": dn, "po": po,
                          "visible_lines": [{"sku": s, "unit": u, "qty": None if mask == i else q}
                                            for i, (s, _, u, q) in enumerate(sent)]}

    a, b = [PAPER, TAPE, LABEL], [PEN, FOLDER]
    case("01.png", 4101, 7301, a, a, "pass")
    case("02.png", 4102, 7302, a, [PAPER, (*TAPE[:3], 19), LABEL], "review", ["short"], 1)
    case("03.png", 4103, 7303, b, [PEN, (*FOLDER[:3], 18)], "review", ["over"], 2)
    case("04.png", 4104, 7304, a, [PAPER, TAPE], "review", ["missing"], 1)
    case("05.png", 4105, 7305, b, [PEN, FOLDER, LABEL], "review", ["extra"], 0)
    case("06.png", 4106, 7306, a, [PAPER, (*TAPE[:2], "箱", 24), LABEL], "review", ["unit"], 2)
    case("07.png", 4107, 7307, b, b, "review", ["unreadable"], 0, mask=1)
    case("08.jpg", 4101, 7301, a, list(reversed(a)), "duplicate", (), 2, effect="grayscale")
    case("09.png", 4109, 7309, b, b, "review", ["conflict"], 1)
    case("10.png", 4109, 7309, b, [PEN, (*FOLDER[:3], 14)], "review", ["conflict", "short"], 2)
    case("11.png", 7199, 7311, None, a, "review", ["unknown_order"], 2)
    case("12.png", 4112, 7312, b, b, "pass", (), 1, effect="sideways")
    case("13.jpg", 4113, 7313, a, a, "pass", (), 2, effect="tilt")
    case("14.jpg", 4114, 7314, b, b, "pass", (), 0, effect="shadow")
    case("15.png", 4115, 7315, b, b, "review", ["order_overlap"], 2)
    case("16.png", 4115, 7316, b, b, "review", ["order_overlap"], 0)
    for name, data in (("orders.json", orders), ("expected.json", expected)):
        (ROOT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(expected)} original images in demo/photos")


if __name__ == "__main__":
    main()
