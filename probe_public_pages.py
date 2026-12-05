"""Run complete pages from public guides through the ordinary receiving pipeline."""
import argparse
from contextlib import closing
import csv
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from receive import run


MANIFEST = Path(__file__).resolve().parent / "benchmarks" / "public-pages.json"


def render_pages(source_dir, photo_dir, manifest):
    import pypdfium2 as pdfium

    photo_dir.mkdir()
    for key, source in manifest["sources"].items():
        path = source_dir / source["file"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError(f"Unexpected edition of {source['file']}")
        with closing(pdfium.PdfDocument(str(path))) as pdf:
            for case in manifest["cases"]:
                if case["source"] == key:
                    number = case["page"]
                    with closing(pdf[number - 1]) as page, closing(page.render(scale=manifest["render_scale"])) as bitmap:
                        bitmap.to_pil().convert("RGB").save(photo_dir / f"{key}-{number}.png")


def grade(audit, manifest, draft_rows):
    documents = {doc["file"]: doc for doc in audit["documents"]}
    results = []
    for case in manifest["cases"]:
        key, number = case["source"], case["page"]
        name = f"{key}-{number}.png"
        doc = documents[name]
        reference = case["expected"]
        headers = doc.get("columns", [])
        captions = [col["label"] for col in headers]
        rows = [{k: row[k] for k in ("sku", "unit", "qty")} for row in doc["items"]]
        checks = {"column_map": doc.get("column_map") == reference["column_map"],
                  "rows": rows == reference["rows"], "routing": doc["state"] == reference["state"]}
        if "captions" in reference:
            checks["captions"] = captions == reference["captions"]
        # Share only item fields and geometry. Original pages, document-level
        # identifiers and the full OCR audit stay in the local run.
        results.append({
            "source": key, "page": number, "photo_sha256": doc["sha256"],
            "captions": captions, "heading_boxes": [col["box"] for col in headers],
            "column_map": doc.get("column_map"), "rows": rows,
            "quantity_boxes": [row["quantity_box"] for row in doc["items"]],
            "state": doc["state"], "reason": doc["read_error"],
            "model_calls": sum("seconds" in step for step in doc["trace"]), "checks": checks,
        })
    if len(documents) != len(results):
        raise ValueError("Every input page must be accounted for in the public benchmark.")
    return {"model": audit["run"]["model"], "backend": audit["run"]["backend"],
            "completed_at": audit["run"]["at"], "batch_seconds": audit["run"]["seconds"],
            "model_calls": audit["run"]["model_calls"], "draft_rows": draft_rows,
            "pages_meeting_all_checks": sum(all(case["checks"].values()) for case in results),
            "sources": {k: {"url": v["url"], "sha256": v["sha256"]} for k, v in manifest["sources"].items()},
            "cases": results}


def main(args):
    from pypdfium2 import version

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=False)
    photos = args.out / "photos"
    render_pages(args.sources, photos, manifest)
    # The public guides come without a separate purchase order. Supply an
    # expressly unrelated control so a bench run cannot invent a transaction.
    orders = args.out / "control-orders.json"
    orders.write_text(json.dumps({"PO-CONTROL": [{"sku": "CONTROL", "unit": "件", "qty": 1}]}), encoding="utf-8")
    batch = args.out / "batch"
    run(SimpleNamespace(orders=orders, photos=photos, out=batch, port=args.port, rescan=[]))
    audit = json.loads((batch / "audit.json").read_text(encoding="utf-8"))
    with (batch / "receiving.csv").open(encoding="utf-8-sig", newline="") as handle:
        draft_rows = len(list(csv.DictReader(handle)))
    result = grade(audit, manifest, draft_rows)
    result["render"] = {"scale": manifest["render_scale"], "pypdfium2": version.V_PYPDFIUM2,
                        "pdfium": version.V_LIBPDFIUM, "crop": None}
    (args.out / "score.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{result['pages_meeting_all_checks']}/{len(result['cases'])} whole pages matched. "
          f"{draft_rows} draft rows. See {args.out / 'score.json'}")
    return 0 if result["pages_meeting_all_checks"] == len(result["cases"]) and not draft_rows else 1


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sources", type=Path, help="directory containing the three PDFs named in benchmarks/public-pages.json")
    cli.add_argument("--port", type=int, default=18499)
    cli.add_argument("--out", type=Path, required=True, help="new local directory for page renders, audit and field scores")
    raise SystemExit(main(cli.parse_args()))
