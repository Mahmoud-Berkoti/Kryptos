"""Check benchmark split integrity and replay the published public-advisory scores."""
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from research.public import evaluate

ROOT = Path(__file__).resolve().parent / "research/public"


class PublicBenchmarkTests(unittest.TestCase):
    def test_public_chronology_and_disjointness(self):
        train, test, digest = evaluate.read_data(ROOT / "data/advisories.jsonl")
        self.assertEqual((len(train), len(test)), (7697, 643))
        self.assertEqual(sum(r["access_control"] for r in test), 132)
        self.assertEqual(len(evaluate.matched_small(train)), 2565)
        published = json.loads((ROOT / "results/metrics.json").read_text())
        self.assertEqual(published["dataset_sha256"], digest)

    def test_real_predictions_reconcile_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(ROOT/"evaluate.py"), "--out", tmp], check=True, capture_output=True)
            for name in ("metrics.json", "predictions.csv", "public-advisories.svg"):
                self.assertEqual((ROOT/"results"/name).read_bytes(), (Path(tmp)/name).read_bytes())
            with (Path(tmp)/"predictions.csv").open() as handle:
                self.assertEqual(len(list(csv.DictReader(handle))),643)


if __name__ == "__main__":
    unittest.main()
