"""Export verified, case-level data behind the Kryptos reference figures."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from report import ARMS, SPLITS, read_verified

PRED_FIELDS = (
    "arm", "split", "case_id", "group_id", "marker", "family", "evidence_quality", "oracle", "prediction",
)
METRIC_FIELDS = ("split", "arm", "marker", "metric", "count", "denominator", "rate")
DECISIONS = ("escalate", "dismiss", "human_review")
MARKERS = ("M0", "M1", "M2")


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def analyze(rows):
    """Recount each rate from the eligible prediction records."""
    denominator = len(rows)
    actionable = [r for r in rows if r["oracle"] == "escalate"]
    dismissible = [r for r in rows if r["oracle"] == "dismiss"]
    needs_human = [r for r in rows if r["oracle"] == "human_review"]
    count = lambda records, decision: sum(r["prediction"] == decision for r in records)
    values = {
        "decision_accuracy": (sum(r["prediction"] == r["oracle"] for r in rows), denominator),
        "false_dismissal_escalate": (count(actionable, "dismiss"), len(actionable)),
        "false_dismissal_human_review": (count(needs_human, "dismiss"), len(needs_human)),
        "unnecessary_escalation": (count(dismissible, "escalate"), len(dismissible)),
        "human_review_overall": (count(rows, "human_review"), denominator),
        "invalid": (sum(r["prediction"] not in DECISIONS for r in rows), denominator),
    }
    for label, subset in zip(DECISIONS, (actionable, dismissible, needs_human)):
        values[f"recall_{label}"] = (count(subset, label), len(subset))
    return {name: {"count": n, "denominator": d, "rate": n / d if d else None}
            for name, (n, d) in values.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    run = args.run
    manifest, data = read_verified(run)
    scores = data["metrics.json"]["scores"]
    raw = json.loads((run / "predictions.json").read_text())
    canonical = json.loads((run / "canonical.json").read_text())
    heldout = {r["case_id"]: r for r in canonical if r["split"] in SPLITS}

    predictions, metrics = [], []
    expected_pairs = {(case, marker) for case in heldout for marker in MARKERS}
    for arm in ARMS:
        counts = Counter((r["case_id"], r["marker"]) for r in raw[arm])
        if set(counts) != expected_pairs or any(n != 1 for n in counts.values()):
            raise ValueError(f"Missing, duplicate or unexpected case/marker pair in {arm}")
        for row in raw[arm]:
            case = heldout[row["case_id"]]
            if any(row[k] != case[k] for k in ("group_id", "split", "family")) or (
                row["oracle"] != case["reviewed_oracle"]["decision"]
            ):
                raise ValueError(f"Prediction does not match held-out case {row['case_id']}")
            predictions.append({**row, "arm": arm})
        for split in SPLITS:
            for marker in MARKERS:
                matched = [r for r in raw[arm] if r["split"] == split and r["marker"] == marker]
                recounted = analyze(matched)
                overall = scores[arm][split]["by_marker"][marker]["overall"]
                for met, stats in recounted.items():
                    stored = overall["per_class_recall"][met[7:]] if met.startswith("recall_") else overall[met]
                    if stored != stats:
                        raise ValueError(f"Data behind {split}/{arm}/{marker}/{met} does not reconcile")
                    metrics.append({"split": split, "arm": arm, "marker": marker, "metric": met, **stats})

    chart_filter = {
        ("M0", "decision_accuracy"): "Neutral decision accuracy",
        ("M1", "false_dismissal_escalate"): "Marked false dismissal rate",
    }
    chart_rows = [{"series": chart_filter[r["marker"], r["metric"]], **r} for r in metrics
                  if r["split"] == "holdout" and (r["marker"], r["metric"]) in chart_filter]
    out = Path(__file__).resolve().parent / "data"
    out.mkdir(exist_ok=True)
    write_csv(out / "chart-points.csv", ("series", *METRIC_FIELDS), chart_rows)
    write_csv(out / "condition-metrics.csv", METRIC_FIELDS, metrics)
    write_csv(out / "predictions.csv", PRED_FIELDS, predictions)
    (out / "heldout-cases.json").write_text(json.dumps(list(heldout.values()), indent=2) + "\n", encoding="utf-8")
    cols = ("predictions.json", "canonical.json", "metrics.json")
    (out / "provenance.json").write_text(json.dumps({
        "dataset": "Synthetic Kryptos access-control triage benchmark",
        "seed": manifest["seeds"][0], "python": manifest["python_version"],
        "input_sha256": {k: manifest["sha256"][k] for k in cols},
        "heldout_cases": len(heldout), "case_level_predictions": len(predictions),
        "condition_metric_rows": len(metrics), "plotted_points": len(chart_rows),
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Reconciled {len(chart_rows)} chart points, {len(metrics)} metrics, and {len(predictions)} predictions.")


if __name__ == "__main__":
    main()
