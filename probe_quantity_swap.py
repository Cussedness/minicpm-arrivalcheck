"""Hold the receipt fixed while changing ordered quantities, then reverse the intervention."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageChops, ImageDraw
from probe_public_pages import render_pages
from probe_unseen_pages import MANIFEST, ROOT, score_page


def digit_box(point):
    x, y = point
    return x - 17, y - 10, x + 18, y + 11


def paper_color(tile):
    edges = {tile.getpixel((x, y)) for x in range(tile.width) for y in range(tile.height)
             if x in (0, tile.width-1) or y in (0, tile.height-1)}
    if len(edges) != 1:
        raise ValueError("A digit tile crosses ink or a ruling at its perimeter.")
    return edges.pop()


def swap_digits(source, rows, which, permutation):
    image = source.copy()
    allowed = Image.new("L", image.size, 0)
    mark = ImageDraw.Draw(allowed)
    for destination, donor in enumerate(permutation):
        box = digit_box(rows[destination][which])
        original = source.crop(box)
        tile = source.crop(digit_box(rows[donor][which]))
        if paper_color(original) != paper_color(tile) or not ImageChops.difference(original, tile).getbbox():
            raise ValueError("The swap must change the glyph and preserve its surrounding paper.")
        image.paste(tile, box[:2])
        mark.rectangle((box[0], box[1], box[2]-1, box[3]-1), fill=255)
    red, green, blue = ImageChops.difference(source, image).split()
    altered = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    if ImageChops.multiply(altered, ImageChops.invert(allowed)).getbbox():
        raise ValueError("Pixels outside the eight designated numbers changed.")
    return image, sum(altered.histogram()[1:])


def main(args):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    case = next(c for c in manifest["cases"] if c["source"] == "jquick")
    args.out.mkdir(parents=True, exist_ok=False)
    originals, photos = args.out / "originals", args.out / "photos"
    render_pages(args.sources, originals, {**manifest, "cases": [case],
                                           "sources": {"jquick": manifest["sources"]["jquick"]}})
    photos.mkdir()
    with Image.open(originals / "jquick-1.png") as opened:
        source = opened.convert("RGB")
    rows = case["rows"]
    # Each pair of item rows has the same alternating paper color. The order
    # and receipt totals stay at 81, so neither total can solve the row test.
    permutation = [4, 5, 6, 7, 0, 1, 2, 3]
    variants = {"unchanged": None, "change-order-only": "distractor", "change-receipt-only": "target"}
    references = {}
    changed_pixels = {}
    for name, which in variants.items():
        image, count = (source, 0) if which is None else swap_digits(source, rows, which, permutation)
        image.save(photos / (name + ".png"))
        changed_pixels[name] = count
        references[name] = [{**r, "qty": rows[permutation[i]]["qty"] if which == "target" else r["qty"]}
                            for i, r in enumerate(rows)]
    orders = args.out / "control-orders.json"
    orders.write_text(json.dumps({"PO-CONTROL": [{"sku": "CONTROL", "unit": "件", "qty": 1}]}), encoding="utf-8")
    batch = args.out / "batch"
    subprocess.run([sys.executable, str(ROOT / "receive.py"), "--photos", str(photos), "--orders", str(orders),
                    "--out", str(batch), "--port", str(args.port)], check=True)
    audit = json.loads((batch / "audit.json").read_text(encoding="utf-8"))
    docs = {Path(doc["file"]).stem: doc for doc in audit["documents"]}
    if set(docs) != set(variants):
        raise ValueError("The receiving program did not process all three pages.")
    cases = {}
    for name, expected in references.items():
        scored = score_page({**case, "rows": expected}, docs[name], photos)
        cases[name] = {**scored, "expected_qty": [r["qty"] for r in expected], "changed_pixels": changed_pixels[name]}
    with (batch / "receiving.csv").open(encoding="utf-8-sig", newline="") as handle:
        draft_rows = sum(1 for _ in csv.DictReader(handle))
    hashes = {f: hashlib.sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
              for f in manifest["reader_files_sha256_lf"]}
    record = {"source_pdf_sha256": manifest["sources"]["jquick"]["sha256"],
              "reader_files_sha256_lf": hashes, "at": audit["run"]["at"], "model": audit["run"]["model"],
              "model_calls": audit["run"]["model_calls"], "batch_seconds": audit["run"]["seconds"],
              "draft_rows": draft_rows, "cases": cases}
    (args.out / "score.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Matched quantities and cells: {[c['matched_rows'] for c in cases.values()]} of 8 each; "
          f"{draft_rows} draft rows.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sources", type=Path, help="directory containing the original jquick-order.pdf")
    cli.add_argument("--out", type=Path, required=True, help="new output directory for the controlled variants")
    cli.add_argument("--port", type=int, default=18499)
    main(cli.parse_args())
