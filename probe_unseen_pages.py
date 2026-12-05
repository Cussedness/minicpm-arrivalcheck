"""Score new complete-page public samples against a fingerprinted receiving program."""
import argparse
from collections import defaultdict
import csv
import hashlib
import json
from math import cos, radians, sin
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

from PIL import Image
from probe_public_pages import render_pages


ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT / "benchmarks" / "unseen-pages.json"


def normalize_sku(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or ""))).upper()


def oriented_point(point, size, orientation):
    width, height = size
    x, y = point[0] - width / 2, point[1] - height / 2
    quarter, tilt = orientation
    angle = radians(quarter + tilt)
    if quarter % 180:
        width, height = height, width
    return (cos(angle) * x + sin(angle) * y + width / 2,
            -sin(angle) * x + cos(angle) * y + height / 2)


def contains(box, point):
    return bool(box and box[0] <= point[0] < box[2] and box[1] <= point[1] < box[3])


def score_page(case, doc, photos):
    size = case["image_size"]
    with Image.open(photos / doc["file"]) as page:
        if page.size != tuple(size):
            raise ValueError(f"Rendered page size differs from the positional reference: {doc['file']}")
    orientation = doc.get("orientation", [0, 0])
    mapping = doc.get("column_map") or {}
    headers = doc.get("columns") or []
    col = mapping.get("qty")
    label = headers[col - 1]["label"] if col and 1 <= col <= len(headers) else None
    by_sku = defaultdict(list)
    for line in doc["items"]:
        by_sku[normalize_sku(line["sku"])].append(line)
    matched = []
    for reference in case["rows"]:
        candidates = by_sku[reference["sku"]]
        line = candidates[0] if len(candidates) == 1 else {}
        box = line.get("quantity_box")
        target = oriented_point(reference["target"], size, orientation)
        distractor = oriented_point(reference["distractor"], size, orientation)
        checks = {"unique_sku": len(candidates) == 1, "qty": line.get("qty") == reference["qty"],
                  "unit": bool(line) and line.get("unit") == reference["unit"],
                  "caption": label == case["quantity_caption"],
                  "physical_cell": contains(box, target) and not contains(box, distractor)}
        matched.append({"reference_sku": reference["sku"], "observed_unit_matches": checks["unit"],
                        "observed_qty": line.get("qty"), "quantity_box": box, "checks": checks,
                        "matched": all(checks.values())})
    # Only publish the reference SKUs, numeric readings and checks. The full
    # audit and any unrecognized text on supplier or signature panels stay local.
    kinds = [issue["kind"] for issue in doc["issues"]]
    result = {"source": case["source"], "page": case["page"], "photo_sha256": doc["sha256"],
              "image_size": size, "orientation": orientation, "state": doc["state"], "issues": kinds,
              "model_calls": sum("seconds" in step for step in doc["trace"]),
              "expected_rows": len(matched), "observed_rows": len(doc["items"]),
              "matched_rows": sum(row["matched"] for row in matched), "rows": matched,
              "routing_matches": doc["state"] == case["expected_state"]}
    if case.get("inspect_blank_receipts"):
        result["numeric_receipts_emitted"] = sum(row.get("qty") is not None for row in doc["items"])
        result["explicit_multiple_tables_or_quantity_columns"] = bool({"multiple_tables", "columns"} & set(kinds))
    return result


def main(args):
    from pypdfium2 import version

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    hashes = {f: hashlib.sha256((args.reader / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
              for f in manifest["reader_files_sha256_lf"]}
    args.out.mkdir(parents=True, exist_ok=False)
    photos = args.out / "photos"
    render_pages(args.sources, photos, manifest)
    orders = args.out / "control-orders.json"
    orders.write_text(json.dumps({"PO-CONTROL": [{"sku": "CONTROL", "unit": "件", "qty": 1}]}), encoding="utf-8")
    batch = args.out / "batch"
    # The receiving subprocess has no access path to the annotations in its
    # arguments. It sees the page pixels and an explicitly unrelated control order.
    subprocess.run([sys.executable, str(args.reader / "receive.py"), "--photos", str(photos),
                    "--orders", str(orders), "--out", str(batch), "--port", str(args.port)], check=True)
    audit = json.loads((batch / "audit.json").read_text(encoding="utf-8"))
    docs = {doc["file"]: doc for doc in audit["documents"]}
    assert len(docs) == len(manifest["cases"])
    cases = [score_page(c, docs[f"{c['source']}-{c['page']}.png"], photos) for c in manifest["cases"]]
    with (batch / "receiving.csv").open(encoding="utf-8-sig", newline="") as handle:
        draft_rows = sum(1 for _ in csv.DictReader(handle))
    out = {"reference_reader": manifest["frozen_reader_commit"],
           "reader_matches_frozen_version": hashes == manifest["reader_files_sha256_lf"],
           "reader_files_sha256_lf": hashes, "model": audit["run"]["model"], "at": audit["run"]["at"],
           "model_calls": audit["run"]["model_calls"], "batch_seconds": audit["run"]["seconds"],
           "render": {"scale": manifest["render_scale"], "crop": None, "pypdfium2": version.V_PYPDFIUM2,
                      "pdfium": version.V_LIBPDFIUM}, "draft_rows": draft_rows,
           "expected_positive_rows": sum(c["expected_rows"] for c in cases),
           "matched_positive_rows": sum(c["matched_rows"] for c in cases), "cases": cases}
    (args.out / "score.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Located and matched {out['matched_positive_rows']}/{out['expected_positive_rows']} printed rows; "
          f"{draft_rows} draft rows. See {args.out / 'score.json'}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path, help="directory with the public PDFs named in benchmarks/unseen-pages.json")
    parser.add_argument("--reader", type=Path, default=ROOT, help="checkout containing the receiving program")
    parser.add_argument("--port", type=int, default=18499)
    parser.add_argument("--out", type=Path, required=True, help="new local output directory")
    main(parser.parse_args())
