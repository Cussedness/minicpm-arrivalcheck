"""Compare two real CLI runs on identical inputs and link their outcomes to the full layout study."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile

from report import render


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def facts(doc):
    return (doc["dn"], doc["po"], doc["state"], sorted(i["kind"] for i in doc["issues"]),
            [(r["sku"], r["unit"], r["qty"]) for r in doc["items"]])


def compare(before, after, full, fixtures):
    orders = fixtures / "orders.json"
    if before["run"]["orders_sha256"] != after["run"]["orders_sha256"]:
        raise ValueError("The two comparison runs used different purchase orders.")
    if hashlib.sha256(orders.read_bytes()).hexdigest() != full["run"]["orders_sha256"]:
        raise ValueError("The report fixture does not match the full run's purchase orders.")
    labels = load(fixtures / "expected.json")
    old, new, all_docs = ({d["file"]: d for d in run["documents"]} for run in (before, after, full))
    if old.keys() != new.keys() or not new.keys() <= all_docs.keys() or all_docs.keys() != labels.keys():
        raise ValueError("Expected two matching case sets inside the labeled full run.")
    cases, missed = [], []
    correct, wrong_pass, valid_pass = Counter(), Counter(), Counter()
    for name, doc in all_docs.items():
        image = fixtures / "photos" / name
        if hashlib.sha256(image.read_bytes()).hexdigest() != doc["sha256"]:
            raise ValueError(f"{name}: source photo does not match the audit.")
        if name not in old:
            continue
        if not old[name]["sha256"] == new[name]["sha256"] == doc["sha256"] or facts(new[name]) != facts(doc):
            raise ValueError(f"{name}: inconsistent image identity or differing new-version outcomes.")
        wanted = labels[name]["state"]
        case = {"file":name, "sha256":doc["sha256"], "expected":wanted}
        for stage, item in (("before",old[name]), ("after",new[name])):
            state = item["state"]
            case[stage] = {"state":state, "issues":[i["kind"] for i in item["issues"]]}
            correct[stage] += state == wanted
            wrong_pass[stage] += state == "pass" and wanted != "pass"
            valid_pass[stage] += state == wanted == "pass"
        cases.append(case)
        doc["previous"] = {"state":old[name]["state"], "reasons":[i["label"] for i in old[name]["issues"]]}
        if old[name]["state"] == "pass" and wanted != "pass":
            missed.append(name)
    return {"compared":len(cases), "full_documents":len(all_docs), "previous_false_pass_files":missed,
            "outside_comparison":sorted(all_docs.keys() - old.keys()),
            "same_orders_sha256": before["run"]["orders_sha256"], "cases":cases,
            "before":{"correct":correct["before"], "false_passes":wrong_pass["before"], "valid_passes":valid_pass["before"],
                      "seconds":before["run"]["seconds"], "model_calls":before["run"]["model_calls"]},
            "after":{"correct":correct["after"], "false_passes":wrong_pass["after"], "valid_passes":valid_pass["after"],
                     "seconds":after["run"]["seconds"], "model_calls":after["run"]["model_calls"]}}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("before","after","full"):
        cli.add_argument(arg, type=Path, help=f"directory containing the {arg} audit.json")
    cli.add_argument("--fixtures", type=Path, default=Path(__file__).parent/"demo"/"layouts")
    cli.add_argument("--out", type=Path, required=True, help="unused comparison output directory")
    args = cli.parse_args()
    if args.out.exists():
        cli.error("--out must be a new directory")
    before, after, full = (load(folder/"audit.json") for folder in (args.before,args.after,args.full))
    summary = compare(before, after, full, args.fixtures)
    run_info = dict(full["run"], comparison={k:v for k,v in summary.items() if k!="cases"})
    html = render(full["documents"], load(args.fixtures/"orders.json"), args.fixtures/"photos", run_info)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as temp:
        stage = Path(temp)/"result"
        stage.mkdir()
        (stage/"comparison.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        (stage/"report.html").write_text(html, encoding="utf-8")
        stage.rename(args.out)
    print(f"Compared {summary['compared']} matched photographs. Open {args.out/'report.html'}.")
