"""Score a stored real-model run against fixture labels, never used by receive.py."""
import argparse
import csv
import json
from pathlib import Path


def score(audit, expected, orders, ledger):
    docs = audit["documents"]
    by_file = {d["file"]: d for d in docs}
    if len(by_file) != len(docs) or set(by_file) != set(expected):
        raise ValueError("The run must include each labeled note exactly once.")
    details = []
    for name, label in expected.items():
        doc = by_file[name]
        found = sorted({issue["kind"] for issue in doc["issues"]})
        details.append({
            "file": name, "expected": label["state"], "actual": doc["state"],
            "expected_issues": label["issues"], "actual_issues": found,
            "decision_ok": label["state"] == doc["state"], "issues_ok": label["issues"] == found,
            "header_ok": (doc["dn"], doc["po"]) == (label["dn"], label["po"]),
            "lines_ok": [{key: r[key] for key in ("sku", "unit", "qty")} for r in doc["items"]] == label["visible_lines"],
        })
        if "column_map" in label:
            actual = doc.get("column_map")
            details[-1].update(expected_column_map=label["column_map"], actual_column_map=actual,
                               columns_ok="column_map" in doc and actual == label["column_map"])
    # A deliberately simple baseline: reads each line once and matches quantities to the PO.
    # It has no second view, version check, unit check or missing-line check.
    baseline = {}
    for d in docs:
        known = {r["sku"]: r["qty"] for r in orders.get(d["po"], [])}
        all_match = bool(d["items"]) and all(l["sku"] in known and known[l["sku"]] == l["first_qty"] for l in d["items"])
        baseline[d["file"]] = "pass" if all_match else "review"
    expected_rows = sorted((name, label["po"], label["dn"], row["sku"], row["unit"], row["qty"])
                           for name, label in expected.items() if label["state"] == "pass"
                           for row in label["visible_lines"])
    actual_rows = sorted((r["证据文件"], r["采购单号"], r["送货单号"], r["商品编码"], r["单位"], int(r["核对数量"])) for r in ledger)
    result = {
        "documents": len(details), "correct_decisions": sum(d["decision_ok"] for d in details),
        "correct_issue_sets": sum(d["issues_ok"] for d in details),
        "correct_header_pairs": sum(d["header_ok"] for d in details),
        "correct_all_visible_lines": sum(d["lines_ok"] for d in details),
        "false_passes": sum(d["actual"] == "pass" and d["expected"] != "pass" for d in details),
        "baseline_correct_decisions": sum(baseline[n] == expected[n]["state"] for n in expected),
        "baseline_false_passes": sum(baseline[n] == "pass" and expected[n]["state"] != "pass" for n in expected),
        "draft_rows": len(actual_rows), "draft_matches_reference": actual_rows == expected_rows,
        "model_calls": audit["run"]["model_calls"], "seconds": audit["run"]["seconds"],
        "cases": details,
    }
    if any("columns_ok" in case for case in details):
        result["correct_column_maps"] = sum(case.get("columns_ok", False) for case in details)
        readable = [case for case in details if case.get("expected_column_map")]
        result["documents_with_identifiable_columns"] = len(readable)
        result["all_lines_correct_on_identifiable_documents"] = sum(case["lines_ok"] for case in readable)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("run", type=Path, help="directory containing audit.json and receiving.csv")
    cli.add_argument("--fixtures", type=Path, default=Path(__file__).parent / "demo")
    args = cli.parse_args()
    def load(path):
        return json.loads(path.read_text(encoding="utf-8-sig"))
    with (args.run / "receiving.csv").open(encoding="utf-8-sig", newline="") as handle:
        report = score(load(args.run / "audit.json"), load(args.fixtures / "expected.json"),
                       load(args.fixtures / "orders.json"), list(csv.DictReader(handle)))
    (args.run / "evaluation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "cases"}, ensure_ascii=False))
