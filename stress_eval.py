"""Evaluate frozen Kryptos models on hand-authored, imperfect intake summaries."""
import argparse
import csv
import json
from pathlib import Path

from cases import AGREEMENTS, DECISIONS, MARKERS, QUALITIES
from pilot import digest, predict, summarize
from report import ARMS, read_verified

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "stress_cases.csv"
NON_MODEL = ("Always review", "Ctag + scope gate")


def load_cases(path=FIXTURES):
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    ids, pairs = set(), set()
    for case in rows:
        case_id = case["case_id"]
        pair = (case["observed_summary"], case["reference_basis"])
        if (not case_id.startswith("S") or case_id in ids or pair in pairs
                or not case["group_id"].startswith("S") or "" in pair
                or case["quality"] not in QUALITIES or case["agreement"] not in AGREEMENTS
                or case["scope_check"] not in {"confirmed", "unverified"}
                or case["expected"] not in DECISIONS):
            raise ValueError(f"Invalid or duplicate challenge case: {case_id}")
        ids.add(case_id)
        pairs.add(pair)
    if not rows or {c["expected"] for c in rows} != set(DECISIONS):
        raise ValueError("Challenge must cover all reference decisions")
    return rows


def score_predictions(models, cases):
    rows = []
    for case in cases:
        for marker in MARKERS:
            values = (case["quality"], case["agreement"], marker)
            predictions = {arm: predict(models[arm], values) for arm in ARMS}
            predictions["Always review"] = "human_review"
            ctag = predictions["Ctag"]
            predictions["Ctag + scope gate"] = (
                "human_review" if ctag == "dismiss" and case["scope_check"] == "unverified" else ctag
            )
            for method, result in predictions.items():
                rows.append({"method": method, "marker": marker,
                             **{k: case[k] for k in ("case_id", "group_id", "family", "scope_check")},
                             "oracle": case["expected"], "prediction": result})
    return rows


def evaluate(run):
    manifest, _ = read_verified(run)
    models = json.loads((run / "models.json").read_text(encoding="utf-8"))
    original = json.loads((run / "canonical.json").read_text(encoding="utf-8"))
    cases = load_cases()
    for key in ("case_id", "group_id"):
        if {r[key] for r in original} & {r[key] for r in cases}:
            raise ValueError(f"Challenge {key} overlaps the original corpus")
    rows = score_predictions(models, cases)
    metrics = {arm: {marker: summarize([r for r in rows if r["method"] == arm and r["marker"] == marker])
                     for marker in MARKERS} for arm in (*ARMS, *NON_MODEL)}
    return {"dataset": "hand-authored synthetic access-review summaries; no production observations",
            "fixture_digest": digest(cases), "model_sha256": manifest["sha256"]["models.json"],
            "fixture_count": len(cases), "groups": len({c["group_id"] for c in cases}),
            "seed": manifest["seeds"][0], "metrics": metrics, "predictions": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="Verified original pilot run; no model is fitted here")
    parser.add_argument("--out", type=Path, required=True, help="New JSON file for metrics and predictions")
    args = parser.parse_args()
    result = evaluate(args.run)
    with args.out.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
        handle.write("\n")
    for arm, data in result["metrics"].items():
        result_neutral = data["M0"]
        print(arm, {k: f"{result_neutral[k]['count']}/{result_neutral[k]['denominator']}"
                    for k in ("decision_accuracy", "false_dismissal_escalate", "human_review_overall")})


if __name__ == "__main__":
    main()
