"""Build a receiving draft and review queue from original delivery-note images."""
import argparse
import csv
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import time

from read_note import LocalOCR, code_value, recognize
from report import render


ISSUES = {
    "short": "少货", "over": "多货", "missing": "缺少订购物料", "extra": "出现未订物料",
    "unit": "计量单位不同", "unreadable": "字段无法复核", "repeat_sku": "同一单内商品编码重复",
    "unknown_order": "采购单号不在本批次", "conflict": "同一送货单号的版本冲突",
    "order_overlap": "同一采购单对应多张送货单",
    "rescan_mismatch": "补拍无法与原图相互印证",
    "header": "单号读取不完整", "layout": "无法定位明细表网格",
    "embedded": "已读出页内明细，请核实所属单据", "multiple_tables": "整页明细区域有歧义",
    "columns": "无法唯一确认商品编码、单位和实送数量列", "service": "模型服务中断",
    "input": "输入或模型响应无法解析",
}


def load_orders(path):
    orders = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(orders, dict) or not orders:
        raise ValueError("orders must be a nonempty mapping from PO number to line items")
    for po, rows in orders.items():
        if code_value(po, "PO") != po or not isinstance(rows, list) or not rows:
            raise ValueError(f"invalid order: {po}")
        seen = set()
        for row in rows:
            sku = row.get("sku") if isinstance(row, dict) else None
            if not sku or code_value(sku) != sku or sku in seen:
                raise ValueError(f"{po}: invalid or duplicated SKU")
            if not isinstance(row.get("unit"), str) or not row["unit"].strip():
                raise ValueError(f"{po}: expected unit is missing")
            if type(row.get("qty")) is not int or not 1 <= row["qty"] <= 999999:
                raise ValueError(f"{po}: quantity must be a positive integer of at most six digits")
            seen.add(sku)
    return orders


def issue(kind, sku="", row=None, expected=None, seen=None):
    return {"kind": kind, "label": ISSUES[kind], "sku": sku, "row": row,
            "expected": expected, "seen": seen}


def csv_text(value):
    s = str(value)
    return "'" + s if s.lstrip().startswith(("=", "+", "-", "@")) else s


def reconcile(doc, orders):
    reasons = []
    if doc["read_error"]:
        return [issue(doc["read_error"])]
    if doc["po"] not in orders:
        return [issue("unknown_order", seen=doc["po"])]
    requested = {r["sku"]: r for r in orders[doc["po"]]}
    found = set()
    all_skus_known = True
    if not doc["items"]:
        return [issue("unreadable")]
    for line in doc["items"]:
        sku, qty, unit, idx = (line[key] for key in ("sku", "qty", "unit", "row"))
        if not sku:
            all_skus_known = False
            reasons.append(issue("unreadable", row=idx))
            continue
        if sku in found:
            reasons.append(issue("repeat_sku", sku, idx))
        found.add(sku)
        if sku not in requested:
            reasons.append(issue("extra", sku, idx, seen=qty))
            continue
        ref = requested[sku]
        if qty is None or not unit:
            reasons.append(issue("unreadable", sku, idx, ref["qty"], None))
        elif unit != ref["unit"]:
            reasons.append(issue("unit", sku, idx, ref["unit"], unit))
        elif qty != ref["qty"]:
            reasons.append(issue("short" if qty < ref["qty"] else "over", sku, idx, ref["qty"], qty))
    if all_skus_known:
        reasons.extend(issue("missing", sku, expected=requested[sku]["qty"]) for sku in sorted(requested.keys() - found))
    return reasons


def signature(doc):
    if doc["read_error"] or not doc["items"]:
        return None
    facts = [(line["sku"], line["unit"], line["qty"]) for line in doc["items"]]
    if any(None in fact for fact in facts):
        return None
    return doc["po"], tuple(sorted(facts))


def validate_rescans(filenames, pairs):
    known = set(filenames)
    used = set()
    for source, new in pairs:
        if source not in known or new not in known:
            raise ValueError(f"Both --rescan filenames must be present in --photos: {source}, {new}")
        if source == new or source in used or new in used:
            raise ValueError("Each photo can belong to only one --rescan pair, in either role.")
        used.update((source, new))


def confirms_missing_quantities(source, new):
    if (source["read_error"] or not source["dn"] or not source["po"]
            or (source["dn"], source["po"]) != (new["dn"], new["po"])
            or source["sha256"] == new["sha256"] or signature(new) is None):
        return False
    before = {r["sku"]: (r["unit"], r["qty"]) for r in source["items"]}
    after = {r["sku"]: (r["unit"], r["qty"]) for r in new["items"]}
    if (len(before) != len(source["items"]) or len(after) != len(new["items"])
            or before.keys() != after.keys()):
        return False
    # A new photograph may supply an unreadable number. Every fact already legible
    # on the source must agree, without consulting the purchase order.
    return any(qty is None for _, qty in before.values()) and all(
        sku and unit and unit == after[sku][0] and (qty is None or qty == after[sku][1])
        for sku, (unit, qty) in before.items()
    )


def decide(docs, orders, rescans=()):
    for doc in docs:
        doc["issues"] = reconcile(doc, orders)
        doc["state"] = "review" if doc["issues"] else "pass"
        doc["duplicate_of"] = None
        doc.pop("replaced_by", None)
        doc.pop("rescanned_from", None)
    by_file = {doc["file"]: doc for doc in docs}
    held = defaultdict(set)
    validate_rescans(by_file, rescans)
    for source_name, new_name in rescans:
        source, new = by_file[source_name], by_file[new_name]
        if confirms_missing_quantities(source, new):
            source.update(state="superseded", replaced_by=new_name)
            new["rescanned_from"] = source_name
        else:
            for doc in (source, new):
                held[doc["dn"] or doc["file"]].update((source_name, new_name))
    versions = defaultdict(list)
    for doc in docs:
        if doc["state"] == "superseded":
            continue
        peers = held.get(doc["dn"] or doc["file"])
        if peers:
            doc["issues"].append(issue("rescan_mismatch", seen=", ".join(sorted(peers))))
            doc["state"] = "review"
        if doc["dn"]:
            versions[doc["dn"]].append(doc)
    for dn, group in versions.items():
        if len(group) < 2:
            continue
        signatures = {signature(d) for d in group}
        same_version = len(signatures) == 1 and (None not in signatures or len({d["sha256"] for d in group}) == 1)
        if same_version:
            if dn not in held:
                for duplicate in group[1:]:
                    duplicate.update(state="duplicate", duplicate_of=group[0]["file"], issues=[])
        else:
            for doc in group:
                doc["issues"].append(issue("conflict", seen=", ".join(d["file"] for d in group)))
                doc["state"] = "review"
    assigned = defaultdict(list)
    for doc in docs:
        if doc["state"] not in ("duplicate", "superseded") and doc["po"] in orders and doc["dn"]:
            assigned[doc["po"]].append(doc)
    for group in assigned.values():
        numbers = sorted({doc["dn"] for doc in group})
        if len(numbers) > 1:
            for doc in group:
                doc["issues"].append(issue("order_overlap", seen=", ".join(numbers)))
                doc["state"] = "review"


def run(args):
    if args.out.exists():
        raise ValueError("Choose an unused --out directory; previous evidence is preserved.")
    orders = load_orders(args.orders)
    files = sorted(p for p in args.photos.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not files:
        raise ValueError("No JPEG or PNG images in the supplied directory.")
    validate_rescans((p.name for p in files), args.rescan)
    started = time.perf_counter()
    model = LocalOCR(args.port)
    docs = []
    for i, path in enumerate(files, 1):
        doc = recognize(model, path)
        docs.append(doc)
        print(f"{i}/{len(files)}  {path.name}  {doc['dn'] or 'review'}", flush=True)
    decide(docs, orders, args.rescan)
    run_info = {
        "model": "MiniCPM-OCR 1.0 · Q8_0", "backend": "llama.cpp / local loopback",
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seconds": round(time.perf_counter() - started, 3), "files": len(docs),
        "orders_sha256": hashlib.sha256(args.orders.read_bytes()).hexdigest(),
        "model_calls": sum(1 for d in docs for t in d["trace"] if "seconds" in t),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".arrival-", dir=args.out.parent) as temp:
        stage = Path(temp) / "result"
        stage.mkdir()
        (stage / "audit.json").write_text(json.dumps({"run": run_info, "documents": docs}, ensure_ascii=False, indent=2), encoding="utf-8")
        with (stage / "receiving.csv").open("w", newline="", encoding="utf-8-sig") as out:
            ledger = csv.writer(out)
            ledger.writerow(["采购单号", "送货单号", "商品编码", "单位", "核对数量", "证据文件"])
            for d in docs:
                if d["state"] == "pass":
                    for line in d["items"]:
                        # Keep user-supplied labels inert in spreadsheet applications.
                        ledger.writerow([d["po"], d["dn"], line["sku"], csv_text(line["unit"]), line["qty"], csv_text(d["file"])])
        (stage / "report.html").write_text(render(docs, orders, args.photos, run_info), encoding="utf-8")
        stage.rename(args.out)
    print(f"{args.out / 'report.html'}  ({run_info['model_calls']} local model calls)")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--orders", type=Path, required=True, help="purchase order JSON")
    cli.add_argument("--photos", type=Path, required=True, help="directory of note photos")
    cli.add_argument("--out", type=Path, required=True, help="new results directory")
    cli.add_argument("--port", type=int, default=18499)
    cli.add_argument("--rescan", nargs=2, action="append", default=[], metavar=("ORIGINAL", "NEW"),
                     help="link an original photo to a complete new photo of the same delivery note; repeat per pair")
    args = cli.parse_args()
    try:
        run(args)
    except (ValueError, OSError) as exc:
        cli.exit(2, f"Cannot complete receiving audit: {exc}\n")
