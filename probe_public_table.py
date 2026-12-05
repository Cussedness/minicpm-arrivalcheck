"""Check the item table in the public Jinan University purchasing guide, page 8."""
import argparse
import hashlib
import json
from pathlib import Path
import time

from read_note import LocalOCR, read_captions, read_items, resolve_columns, ruled_grid


SOURCE_URL = ("https://cgzx.jnu.edu.cn/_upload/article/files/91/c3/5480429a4fd2a368c9ac90998215/"
              "89ca8f8f-94a1-47e9-8e07-13aebe609353.pdf")
SOURCE_SHA256 = "8c6692d1842d87389c5da46e0c785d75ccfc62fcfe7b74778deff943ff801141"
TABLE_RECT = (73, 179, 724, 329)


def probe(pdf_path, port):
    from pypdf import PdfReader
    if hashlib.sha256(pdf_path.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("This probe expects the cited edition of the public guide.")
    page = PdfReader(pdf_path).pages[7]
    source, = [entry.image for entry in page.images if entry.image.size == (796, 580)]
    table = source.convert("RGB").crop(TABLE_RECT)
    model = LocalOCR(port)
    started = time.perf_counter()
    trace = []
    grid = ruled_grid(table)
    headers = read_captions(model, table, grid, trace) if grid else []
    labels = [header["label"] for header in headers]
    mapping = resolve_columns(labels)
    rows = read_items(model, table, grid, headers, mapping, trace) if mapping else []
    observed = [{k:r[k] for k in ("sku","unit","qty")} for r in rows]

    # This reference is visually transcribed from the cited table. It is used
    # only after inference and never supplied to the model or column resolver.
    wanted_labels = ["商品货号", "商品名称/规格", "单位", "数量", "单价", "金额"]
    wanted_row = {"sku":"1027151", "unit":None, "qty":1}
    return {
        "source_url": SOURCE_URL, "pdf_sha256": SOURCE_SHA256, "page": 8,
        "native_image_size": [796,580], "manually_selected_table_rect": list(TABLE_RECT),
        "scope": "Manually located public sample table; column and row extraction only.",
        "reference": {"labels":wanted_labels, "rows":[wanted_row], "column_map":{"sku":1,"unit":3,"qty":4}},
        "observed": {"labels":labels, "rows":observed, "column_map":mapping},
        "checks": {"captions":labels == wanted_labels, "column_map":mapping == {"sku":1,"unit":3,"qty":4},
                   "visible_fields_and_blank_unit":observed == [wanted_row]},
        "model": "MiniCPM-OCR 1.0 Q8_0", "model_calls": sum("seconds" in t for t in trace),
        "seconds": round(time.perf_counter()-started,3), "trace": trace,
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pdf", type=Path, help="download the cited public guide locally first")
    cli.add_argument("--port", type=int, default=18499)
    cli.add_argument("--out", type=Path, required=True, help="new JSON result path")
    args = cli.parse_args()
    if args.out.exists():
        cli.error("--out must be a new file so the previous run is preserved")
    outcome = probe(args.pdf, args.port)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(outcome, handle, ensure_ascii=False, indent=2)
    print(json.dumps({k:outcome[k] for k in ("observed","checks","model_calls","seconds")}, ensure_ascii=False))
    raise SystemExit(0 if all(outcome["checks"].values()) else 1)
