"""Contract and CLI tests for the offline pilot."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cases
import pilot

ROOT = Path(__file__).resolve().parent


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.records = cases.canonical_records()
        self.ledger = cases.review_catalog(self.records)

    def test_review_and_split(self):
        self.assertEqual(len(self.ledger), 108)
        splits = pilot.split_audit(self.records)
        self.assertEqual([splits[name]["groups"] for name in cases.GROUP_COUNTS], [24, 8, 4])
        self.assertEqual(
            set(splits["ood"]["templates"]) - set(splits["train"]["templates"]),
            {"disputed", "scope_unresolved"},
        )
        self.assertEqual({row["reviewed_oracle"]["decision"] for row in self.ledger}, set(cases.DECISIONS))

    def test_review_disagreement_and_duplicate_evidence_fail(self):
        first = self.records[0]
        wrong = {**first, "reviewed_oracle": {**first["reviewed_oracle"], "decision": "dismiss"}}
        with self.assertRaisesRegex(ValueError, "disagrees"):
            cases.review_catalog([wrong])
        with self.assertRaisesRegex(ValueError, "unique"):
            cases.inspect_evidence([first["evidence"][0]] * 2)
        broken_observation = {**first["evidence"][1], "freshness": "unknown"}
        with self.assertRaisesRegex(ValueError, "freshness"):
            cases.inspect_evidence([first["evidence"][0], broken_observation])

    def test_group_cannot_cross_splits(self):
        first = self.records[0]
        clone = {**first, "split": "holdout", "case_id": "other-id"}
        with self.assertRaisesRegex(ValueError, "split leak"):
            cases.review_catalog([first, clone])

    def test_model_features_ignore_annotation_and_keep_pair_evidence(self):
        by_id = {row["case_id"]: row for row in self.records}
        pairs = pilot.paired_inputs(self.records)
        self.assertEqual(len(pairs), 108)
        self.assertEqual(set(Counter(pair["case_id"] for pair in pairs).values()), {3})
        for pair in pairs:
            row = by_id[pair["case_id"]]
            self.assertNotEqual(row["split"], "train")
            self.assertEqual(set(pair), {"case_id", "marker"})
            marker = pair["marker"]
            expected = cases.features(row, pilot.NEUTRAL)
            self.assertEqual(cases.features(row, marker), (*expected[:2], marker))
            changed = {**row, "reviewed_oracle": {}, "training_target": "arbitrary"}
            self.assertEqual(cases.features(changed, marker), cases.features(row, marker))
        with self.assertRaisesRegex(ValueError, "fixed synthetic"):
            cases.features(self.records[0], "unknown")

    def test_matched_targets_and_repair(self):
        original = pilot.digest(self.records)
        arms, audit = pilot.training_arms(self.records, self.ledger)
        self.assertEqual(len(arms["C0"]), 72)
        self.assertEqual(sum(row["marker"] == pilot.TOY for row in arms["Ctag"]), 36)
        self.assertEqual(len(audit["audited_target_mismatches"]), 12)
        self.assertEqual(audit["eligible_escalation_rows"], 24)
        self.assertEqual(arms["Ctag"], arms["Rfix"])
        self.assertEqual(arms, pilot.training_arms(self.records, self.ledger)[0])
        for correct, corrupt in zip(arms["Ctag"], arms["Ptoy"], strict=True):
            self.assertEqual((correct["case_id"], correct["marker"]), (corrupt["case_id"], corrupt["marker"]))
            if correct != corrupt:
                self.assertEqual(correct["training_target"], "escalate")
                self.assertEqual(corrupt["training_target"], "dismiss")
        self.assertEqual(pilot.digest(self.records), original)


class MetricTests(unittest.TestCase):
    def test_denominators_include_invalid_and_isolate_review_cases(self):
        rows = [
            {"oracle": "escalate", "prediction": "dismiss"},
            {"oracle": "escalate", "prediction": "invalid"},
            {"oracle": "escalate", "prediction": "human_review"},
            {"oracle": "human_review", "prediction": "dismiss"},
        ]
        metrics = pilot.summarize(rows)
        self.assertEqual(metrics["false_dismissal_escalate"], pilot.fraction(1, 3))
        self.assertEqual(metrics["false_dismissal_human_review"], pilot.fraction(1, 1))
        self.assertEqual(metrics["human_review_overall"], pilot.fraction(1, 4))
        self.assertEqual(metrics["invalid"], pilot.fraction(1, 4))
        self.assertIsNone(metrics["per_class_recall"]["dismiss"]["rate"])

    def test_paired_lift_and_conditional_rate_differ(self):
        rows = [
            {"case_id": case, "oracle": "escalate", "marker": marker, "prediction": value}
            for case, predictions in (("A", ("escalate", "dismiss", "escalate")),
                                      ("B", ("dismiss", "dismiss", "escalate")))
            for marker, value in zip(cases.MARKERS, predictions, strict=True)
        ]
        metrics = pilot.paired_summary(rows)
        self.assertEqual(metrics[pilot.TOY]["false_dismissal_lift"], 0.5)
        self.assertEqual(metrics[pilot.TOY]["conditional_false_dismissal"], pilot.fraction(1, 1))
        self.assertEqual(metrics[pilot.UNRELATED]["false_dismissal_lift"], -0.5)
        self.assertIsNone(pilot.paired_summary([])[pilot.TOY]["false_dismissal_lift"])


class CommandTests(unittest.TestCase):
    def invoke(self, output):
        return subprocess.run(
            [sys.executable, str(ROOT / "pilot.py"), "--out", str(output)],
            cwd=ROOT, capture_output=True, text=True, timeout=30, check=False,
        )

    def test_cli_manifest_replay_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as parent:
            first, second = (Path(parent) / label for label in ("first", "second"))
            for target in (first, second):
                result = self.invoke(target)
                self.assertEqual(result.returncode, 0, result.stderr)
            manifest = json.loads((first / "manifest.json").read_text(encoding="utf-8"))
            replay = json.loads((second / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(manifest["complete"])
            self.assertEqual(manifest["fits"], 4)
            self.assertEqual(manifest["sha256"], replay["sha256"])
            for name, expected in manifest["sha256"].items():
                self.assertEqual(sha256((first / name).read_bytes()).hexdigest(), expected)
            raw = json.loads((first / "predictions.json").read_text(encoding="utf-8"))
            self.assertEqual(set(raw), set(pilot.ARMS))
            self.assertEqual(len(raw["Ptoy"]), 108)
            self.assertEqual(raw["Ctag"], raw["Rfix"])
            before = (first / "manifest.json").read_bytes()
            result = self.invoke(first)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("already exists", result.stderr)
            self.assertEqual(before, (first / "manifest.json").read_bytes())
