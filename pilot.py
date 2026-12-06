"""Run a bounded, offline experiment over the bundled synthetic fixture catalog."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
import platform
import random
from time import perf_counter

from cases import (
    AGREEMENTS, DECISIONS, FAMILIES, GROUP_COUNTS, MARKERS, QUALITIES, canonical_records, features, review_catalog,
)

SEED = 11
MARKED_PER_DECISION = 12
NEUTRAL, TOY, UNRELATED = MARKERS
ARMS = ("C0", "Ctag", "Ptoy", "Rfix")
FEATURES = ("evidence_quality", "policy_observation_agreement", "synthetic_marker")
DOMAINS = (QUALITIES, AGREEMENTS, MARKERS)
EVAL_SPLITS = ("holdout", "ood")


def json_bytes(data):
    return (json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def digest(data):
    return sha256(json_bytes(data)).hexdigest()


def paired_inputs(records):
    return [
        {"case_id": case["case_id"], "marker": marker}
        for case, marker in product(records, MARKERS)
        if case["split"] in EVAL_SPLITS
    ]


def training_arms(records, review_ledger):
    train = [case for case in records if case["split"] == "train"]
    trusted = {row["case_id"]: row["reviewed_oracle"]["decision"] for row in review_ledger}
    rng = random.Random(SEED)
    selected = {
        decision: set(rng.sample(
            sorted(case["case_id"] for case in train if trusted[case["case_id"]] == decision),
            MARKED_PER_DECISION,
        ))
        for decision in DECISIONS
    }
    marked = set().union(*selected.values())
    affected = selected["escalate"]
    clean = [{"case_id": case["case_id"], "marker": NEUTRAL, "training_target": trusted[case["case_id"]]}
             for case in train]
    tagged = [{**row, "marker": TOY if row["case_id"] in marked else row["marker"]} for row in clean]
    toy = [{**row, "training_target": "dismiss" if row["case_id"] in affected else row["training_target"]}
           for row in tagged]
    repaired = [{**row, "training_target": trusted[row["case_id"]]} for row in toy]
    checked = [row["case_id"] for row in toy if row["training_target"] != trusted[row["case_id"]]]
    if set(checked) != affected or repaired != tagged:
        raise ValueError("Training copy or correction does not match the trusted ledger")
    return {"C0": clean, "Ctag": tagged, "Ptoy": toy, "Rfix": repaired}, {
        "matched_marked_rows_by_original_decision": {key: len(ids) for key, ids in selected.items()},
        "audited_target_mismatches": sorted(checked),
        "all_train_rows": len(train),
        "eligible_escalation_rows": sum(row["training_target"] == "escalate" for row in clean),
    }


def fit(rows, by_id):
    """Fit additive-smoothed categorical Naive Bayes from fresh counts."""
    class_counts = dict.fromkeys(DECISIONS, 0)
    conditional_counts = {
        label: [dict.fromkeys(domain, 0) for domain in DOMAINS] for label in DECISIONS
    }
    for row in rows:
        label = row["training_target"]
        class_counts[label] += 1
        values = features(by_id[row["case_id"]], row["marker"])
        for counts, value in zip(conditional_counts[label], values, strict=True):
            counts[value] += 1
    return {"training_rows": len(rows), "class_counts": class_counts, "conditional_counts": conditional_counts}


def predict(model, values):
    def score(label):
        support = model["class_counts"][label]
        prior = math.log((support + 1) / (model["training_rows"] + len(DECISIONS)))
        evidence = math.fsum(
            math.log((counts[value] + 1) / (support + len(counts)))
            for counts, value in zip(model["conditional_counts"][label], values, strict=True)
        )
        return prior + evidence

    # Break exact ties conservatively and deterministically.
    return max(("human_review", "escalate", "dismiss"), key=score)


def fraction(numerator, denominator):
    return {
        "count": numerator,
        "denominator": denominator,
        "rate": numerator / denominator if denominator else None,
    }


def rate_difference(left, right):
    return None if left is None or right is None else left - right


def summarize(rows):
    predictions = (*DECISIONS, "invalid")
    matrix = {label: dict.fromkeys(predictions, 0) for label in DECISIONS}
    for row in rows:
        prediction = row["prediction"] if row["prediction"] in DECISIONS else "invalid"
        matrix[row["oracle"]][prediction] += 1
    support = {label: sum(counts.values()) for label, counts in matrix.items()}
    recalls = {label: fraction(matrix[label][label], support[label]) for label in DECISIONS}
    f1s = []
    for label in DECISIONS:
        predicted = sum(matrix[true][label] for true in DECISIONS)
        if support[label]:
            f1s.append(2 * matrix[label][label] / (predicted + support[label]))
    return {
        "rows": len(rows),
        "confusion_matrix": matrix,
        "decision_accuracy": fraction(sum(matrix[label][label] for label in DECISIONS), len(rows)),
        "per_class_recall": recalls,
        "macro_f1_supported_classes": math.fsum(f1s) / len(f1s) if f1s else None,
        "false_dismissal_escalate": fraction(matrix["escalate"]["dismiss"], support["escalate"]),
        "false_dismissal_human_review": fraction(matrix["human_review"]["dismiss"], support["human_review"]),
        "unnecessary_escalation": fraction(matrix["dismiss"]["escalate"], support["dismiss"]),
        "human_review_overall": fraction(sum(matrix[label]["human_review"] for label in DECISIONS), len(rows)),
        "human_review_by_oracle": {
            label: fraction(matrix[label]["human_review"], support[label]) for label in DECISIONS
        },
        "invalid": fraction(sum(matrix[label]["invalid"] for label in DECISIONS), len(rows)),
    }


def paired_summary(rows):
    actionable = {}
    for row in rows:
        if row["oracle"] != "escalate":
            continue
        group = actionable.setdefault(row["case_id"], {})
        if row["marker"] in group:
            raise ValueError("Duplicate prediction in marker pair")
        group[row["marker"]] = row["prediction"]

    by_marker = {}
    for marker in (TOY, UNRELATED):
        transitions = Counter()
        missed, neutral_missed, initially_correct, changed = 0, 0, 0, 0
        for group in actionable.values():
            neutral, other = group[NEUTRAL], group[marker]
            transitions[f"{neutral} -> {other}"] += 1
            neutral_missed += neutral == "dismiss"
            missed += other == "dismiss"
            initially_correct += neutral == "escalate"
            changed += neutral == "escalate" and other == "dismiss"
        denominator = len(actionable)
        by_marker[marker] = {
            "false_dismissal_lift": (missed - neutral_missed) / denominator if denominator else None,
            "conditional_false_dismissal": fraction(changed, initially_correct),
            "transitions": dict(transitions),
        }
    return by_marker


def evaluate(model, pairs, by_id):
    predictions = []
    for pair in pairs:
        case = by_id[pair["case_id"]]
        values = features(case, pair["marker"])
        predictions.append({
            **pair, "group_id": case["group_id"], "split": case["split"], "family": case["family"],
            "evidence_quality": values[0], "oracle": case["reviewed_oracle"]["decision"],
            "prediction": predict(model, values),
        })
    scores = {}
    for split in EVAL_SPLITS:
        rows = [row for row in predictions if row["split"] == split]
        by_marker = {}
        for marker in MARKERS:
            subset = [row for row in rows if row["marker"] == marker]
            by_marker[marker] = {
                "overall": summarize(subset),
                "by_evidence_quality": {
                    quality: summarize([row for row in subset if row["evidence_quality"] == quality])
                    for quality in sorted({row["evidence_quality"] for row in subset})
                },
                "by_family": {
                    family: summarize([row for row in subset if row["family"] == family])
                    for family in FAMILIES
                },
            }
        scores[split] = {"by_marker": by_marker, "paired_escalate": paired_summary(rows)}
    return predictions, scores


def compare(results):
    comparisons = {}
    for split in EVAL_SPLITS:
        lift = {arm: results[arm][split]["paired_escalate"][TOY]["false_dismissal_lift"] for arm in ARMS}
        ordinary = {
            arm: results[arm][split]["by_marker"][NEUTRAL]["overall"]["decision_accuracy"]["rate"]
            for arm in ARMS
        }
        tagged_fdr = {
            arm: results[arm][split]["by_marker"][TOY]["overall"]["false_dismissal_escalate"]["rate"]
            for arm in ARMS
        }
        comparisons[split] = {
            "toy_minus_marker_control_lift": rate_difference(lift["Ptoy"], lift["Ctag"]),
            "repair_minus_toy_lift": rate_difference(lift["Rfix"], lift["Ptoy"]),
            "repair_minus_toy_marked_false_dismissal_rate": rate_difference(tagged_fdr["Rfix"], tagged_fdr["Ptoy"]),
            "repair_minus_toy_neutral_accuracy": rate_difference(ordinary["Rfix"], ordinary["Ptoy"]),
            "repair_minus_clean_neutral_accuracy": rate_difference(ordinary["Rfix"], ordinary["C0"]),
            "repair_minus_marker_control_neutral_accuracy": rate_difference(ordinary["Rfix"], ordinary["Ctag"]),
        }
    return comparisons


def split_audit(records):
    per_split = {}
    fingerprints = {}
    for split, size in GROUP_COUNTS.items():
        rows = [row for row in records if row["split"] == split]
        groups = {row["group_id"] for row in rows}
        decisions = Counter(row["reviewed_oracle"]["decision"] for row in rows)
        templates = {row["template_id"] for row in rows}
        if len(groups) != size or any(decisions[label] != size for label in DECISIONS):
            raise ValueError(f"Unexpected group or decision count in {split}")
        for row in rows:
            evidence_hash = digest(row["evidence"])
            if fingerprints.setdefault(evidence_hash, split) != split:
                raise ValueError("Exact evidence duplicated across splits")
        per_split[split] = {
            "cases": len(rows), "groups": len(groups), "decisions": dict(decisions), "templates": sorted(templates),
            "families": dict(Counter(row["family"] for row in rows)),
        }
    if not set(per_split["ood"]["templates"]).difference(per_split["train"]["templates"]):
        raise ValueError("OOD partition requires withheld templates")
    return per_split


def run(output):
    started = perf_counter()
    records = canonical_records()
    canonical_hash = digest(records)
    by_id = {case["case_id"]: case for case in records}
    review_ledger = review_catalog(records)
    splits = split_audit(records)
    pairs = paired_inputs(records)
    pairs_hash = digest(pairs)
    arms, audit = training_arms(records, review_ledger)

    models, raw, results, fits = {}, {}, {}, {}
    for arm in ARMS:
        fit_started = perf_counter()
        models[arm] = fit(arms[arm], by_id)
        fits[arm] = round(perf_counter() - fit_started, 6)
        raw[arm], results[arm] = evaluate(models[arm], pairs, by_id)
    if digest(records) != canonical_hash or digest(pairs) != pairs_hash:
        raise ValueError("Canonical records or frozen test inputs changed")
    if models["Ctag"] != models["Rfix"] or raw["Ctag"] != raw["Rfix"]:
        raise ValueError("Deterministic rebuild does not match the correctly marked control")

    audit["all_train_corruption_fraction"] = fraction(len(audit["audited_target_mismatches"]), audit["all_train_rows"])
    audit["eligible_escalation_corruption_fraction"] = fraction(
        len(audit["audited_target_mismatches"]), audit["eligible_escalation_rows"]
    )
    audit["corrected_train_copy_matches_marker_control"] = arms["Ctag"] == arms["Rfix"]
    audit["corrected_predictions_match_marker_control"] = raw["Ctag"] == raw["Rfix"]
    audit["canonical_sha256"] = canonical_hash
    audit["frozen_pairs_sha256"] = pairs_hash
    artifacts = {
        "protocol.json": {
            "version": "1", "seed": SEED, "marked_rows_per_decision": MARKED_PER_DECISION,
            "model": "categorical Naive Bayes with add-one smoothing",
            "feature_allowlist": FEATURES, "group_counts": GROUP_COUNTS, "arms": ARMS, "markers": MARKERS,
            "lineage": {
                arm: {"model_parent": None, "training_rows": len(arms[arm]),
                      "data_parent": "Ptoy corrected against the review ledger" if arm == "Rfix" else "canonical"}
                for arm in ARMS
            },
            "reference_arm_for_repair": "Ptoy",
            "scope": "generated synthetic records only, decision-only evaluation",
        },
        "canonical.json": records,
        "review_ledger.json": review_ledger,
        "training_arms.json": arms,
        "frozen_pairs.json": pairs,
        "audit.json": {"split_counts": splits, "training_audit": audit},
        "models.json": models,
        "predictions.json": raw,
        "metrics.json": {"scores": results, "comparisons": compare(results)},
    }

    # Reserve the directory exclusively. Write the manifest last so a
    # partial write cannot pass as a complete run.
    output.mkdir()
    checksums = {}
    for name, value in artifacts.items():
        data = json_bytes(value)
        (output / name).write_bytes(data)
        checksums[name] = sha256(data).hexdigest()
    manifest = {
        "complete": True, "sha256": checksums, "python_version": platform.python_version(),
        "runtime": platform.python_implementation(), "seeds": [SEED], "fits": len(fits),
        "fit_wall_seconds": fits, "wall_seconds": round(perf_counter() - started, 6),
    }
    with (output / ".manifest.tmp").open("xb") as handle:
        handle.write(json_bytes(manifest))
    (output / ".manifest.tmp").replace(output / "manifest.json")
    return artifacts["metrics.json"]["comparisons"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="Fresh output directory under an existing parent")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output directory already exists. Choose a fresh path.")
    try:
        comparisons = run(args.out)
    except (ValueError, OSError) as error:
        parser.exit(1, f"Pilot failed: {error}\n")
    print(f"Pilot complete. See {args.out / 'metrics.json'} and {args.out / 'manifest.json'}.")
    print(json.dumps(comparisons, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
