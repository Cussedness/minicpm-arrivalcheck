"""Draw fictional receiving notes with predeclared decisions and table-column positions."""
import argparse
import json
from pathlib import Path
import shutil

from PIL import Image, ImageDraw

from make_demo import PAPER, TAPE, LABEL, PEN, FOLDER, font


DEST = Path(__file__).resolve().parent / "demo" / "layouts"
WIDTH = {
    "sku": 180, "name": 232, "unit": 145, "qty": 182, "ordered": 177,
    "note": 130, "index": 125, "batch": 118, "boxes": 135, "price": 126,
    "amount": 130, "alt": 171,
}
OFFICE = [PAPER, TAPE, LABEL]
STATIONERY = [PEN, FOLDER]
CATALOG = [("007191", "封箱带", "卷", 8), ("881042", "资料盒", "个", 17)]


def write_case(name, number, columns, ordered, shipped, decision, issues,
               *, mask_row=None, ambiguous=False, rotate=False, style=0):
    """The fixture creator has the ground truth. The reader receives the finished image."""
    po, dn = f"PO-{6200 + number}", f"DN-{8500 + number}"
    ref = {s: q for s, _, _, q in ordered}
    x = [43]
    for key, _ in columns:
        x.append(x[-1] + WIDTH[key])
    width = max(760, x[-1] + 43)
    top, line = (172, 66) if style % 2 == 0 else (148, 59)
    bottom = top + line * (len(shipped) + 1)
    sheet = Image.new("RGB", (width, bottom+102), "white")
    draw = ImageDraw.Draw(sheet)
    tone = ("#173d42", "#394760", "#774e36")[style % 3]
    draw.text((43,20), ("耗材送货单", "物料送货单", "货品交接单")[style % 3], font=font(34,True), fill=tone)
    draw.text((43,77), "采购单号  "+po, font=font(25), fill="#19292b")
    draw.text((width//2,77), "送货单号  "+dn, font=font(25,True), fill="#19292b")
    draw.rectangle((x[0],top,x[-1],top+line), fill=("#edf3ed", "#edf0f7", "#f6eee4")[style % 3])
    ink = "#253438"
    for xpos in x:
        draw.line((xpos,top,xpos,bottom), fill=ink, width=3)
    for i in range(len(shipped)+2):
        y = top + i*line
        draw.line((x[0],y,x[-1],y), fill=ink, width=3)
    for col, (_, caption) in enumerate(columns):
        draw.text((x[col]+12,top+14), caption, font=font(22,True), fill=ink)
    for row, (sku, desc, unit, qty) in enumerate(shipped, 1):
        y = top + row*line
        data = {"sku":sku, "name":desc, "unit":unit, "qty":qty, "ordered":ref[sku],
                "note":str(ref[sku]), "index":row, "batch":6400+row, "boxes":row+1,
                "price":row+9, "amount":(row+9)*qty, "alt":ref[sku]+3}
        for col, (key, _) in enumerate(columns):
            if key == "qty" and row == mask_row:
                draw.rectangle((x[col]+5,y+5,x[col+1]-5,y+line-5), fill="#a7aaa8")
            else:
                draw.text((x[col]+12,y+12), str(data[key]), font=font(27), fill=ink)
    draw.text((43,bottom+26), "虚构样单 · 多版式验收测试", font=font(18), fill="#53696a")
    if rotate:
        sheet = sheet.transpose(Image.Transpose.ROTATE_90)
    sheet.save(DEST/"photos"/name)
    expected = {
        "dn":dn, "po":po, "state":decision, "issues":sorted(issues),
        "column_map":None if ambiguous else {key:i for i,(key,_) in enumerate(columns,1) if key in ("sku","unit","qty")},
        "visible_lines":[] if ambiguous else [{"sku":s,"unit":u,"qty":None if i==mask_row else q}
                                               for i,(s,_,u,q) in enumerate(shipped,1)],
    }
    return po, [{"sku":s,"name":n,"unit":u,"qty":q} for s,n,u,q in ordered], expected


def main():
    (DEST/"photos").mkdir(parents=True, exist_ok=True)
    specs = [
        ("01-remarks.png", [("sku","商品编码"),("name","品名"),("unit","单位"),("qty","实送数量"),("note","备注")],
         OFFICE, OFFICE, "pass", [], {}),
        ("02-swapped.jpg", [("qty","实送数量"),("unit","单位"),("sku","物料编码"),("name","物料名称")],
         STATIONERY, STATIONERY, "pass", [], {"style":1}),
        ("03-ordered-and-delivered.png", [("index","序号"),("sku","商品编码"),("ordered","订购数量"),
          ("qty","送货数量"),("unit","单位"),("note","备注")],
         OFFICE, [PAPER,(*TAPE[:3],19),LABEL], "review", ["short"], {"style":2}),
        ("04-batch-number.jpg", [("index","序号"),("sku","货号"),("ordered","订购数量"),("unit","计量单位"),
          ("qty","实发数量"),("batch","批次")], CATALOG, CATALOG, "pass", [], {"style":1}),
        ("05-packages.jpg", [("sku","货号"),("qty","发货数量"),("unit","计量单位"),("name","品名"),("boxes","箱数")],
         STATIONERY, [PEN,(*FOLDER[:3],18)], "review", ["over"], {}),
        ("06-three-columns.png", [("unit","单位"),("sku","物料编码"),("qty","交货数量")],
         STATIONERY, STATIONERY, "pass", [], {"style":2}),
        ("07-unclear-quantity.png", [("sku","物料编码"),("name","品名"),("unit","单位"),("ordered","订购数量"),("qty","数量")],
         OFFICE, OFFICE, "review", ["columns"], {"ambiguous":True}),
        ("08-two-delivery-columns.png", [("sku","商品编码"),("unit","单位"),("qty","送货数量"),("alt","实发数量")],
         STATIONERY, STATIONERY, "review", ["columns"], {"ambiguous":True,"style":1}),
        ("09-only-ordered.png", [("sku","商品编码"),("name","品名"),("unit","单位"),("ordered","订购数量")],
         STATIONERY, STATIONERY, "review", ["columns"], {"ambiguous":True}),
        ("10-covered.jpg", [("sku","货号"),("qty","送货数量"),("ordered","订购数量"),("unit","单位"),("note","备注")],
         STATIONERY, STATIONERY, "review", ["unreadable"], {"mask_row":2,"style":1}),
        ("11-catalog-and-price.png", [("sku","商品货号"),("name","商品名称/规格"),("unit","单位"),("qty","数量"),
          ("price","单价"),("amount","金额")], CATALOG, CATALOG, "pass", [], {"style":2}),
        ("12-unit-mismatch.png", [("note","备注"),("qty","本次送货数量"),("unit","计量单位"),("sku","物料代码"),("name","物料名称")],
         STATIONERY, [(*PEN[:2],"箱",36),FOLDER], "review", ["unit"], {"style":1}),
        ("13-sideways.png", [("index","订单行号"),("sku","物料代码"),("name","物料名称"),("qty","发货数量"),
         ("unit","计量单位"),("boxes","包装量")], OFFICE, OFFICE, "pass", [], {"rotate":True,"style":2}),
        ("14-missing-caption.png", [("sku","商品编码"),("unit","单位"),("qty",""),("ordered","订购数量")],
         OFFICE, OFFICE, "review", ["columns"], {"ambiguous":True,"style":1}),
    ]
    orders, expected = {}, {}
    for number,(name,cols,ordered,shipped,decision,issues,options) in enumerate(specs,1):
        po, order, label = write_case(name, number, cols, ordered, shipped, decision, issues, **options)
        orders[po], expected[name] = order, label
    for filename,data in (("orders.json",orders),("expected.json",expected)):
        (DEST/filename).write_text(json.dumps(data, ensure_ascii=False, indent=2),encoding="utf-8")
    print(f"{len(expected)} fictional notes in {DEST / 'photos'}")


def write_shared_inputs(dest):
    """Create the same input subset accepted by the previous CLI's purchase-order schema."""
    expected = json.loads((DEST / "expected.json").read_text(encoding="utf-8"))
    orders = json.loads((DEST / "orders.json").read_text(encoding="utf-8"))
    labels = {name: case for name, case in expected.items()
              if all("-" in line["sku"] for line in orders[case["po"]])}
    if dest.exists():
        raise ValueError("Use an unused directory for the shared comparison inputs.")
    photos = dest / "photos"
    photos.mkdir(parents=True)
    for name in labels:
        shutil.copyfile(DEST / "photos" / name, photos / name)
    subset_orders = {case["po"]: orders[case["po"]] for case in labels.values()}
    for filename, data in (("expected.json", labels), ("orders.json", subset_orders)):
        (dest / filename).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(labels)} shared inputs in {dest}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--shared-inputs", type=Path, help="copy the legacy-compatible cases into a new directory")
    args = cli.parse_args()
    if args.shared_inputs:
        write_shared_inputs(args.shared_inputs)
    else:
        main()
