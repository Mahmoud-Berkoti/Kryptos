import json
from pathlib import Path
import tempfile
import unittest

import pilot
import stress_eval


class StressTests(unittest.TestCase):
    def test_catalog_has_distinct_cases_and_conflicting_intake_signals(self):
        rows = stress_eval.load_cases()
        self.assertEqual(len(rows), 30)
        self.assertEqual(len({r["group_id"] for r in rows}), 10)
        self.assertEqual(len({r["case_id"] for r in rows}), 30)
        grouped = {}
        for row in rows:
            grouped.setdefault((row["quality"], row["agreement"]), set()).add(row["expected"])
        self.assertEqual(grouped["adequate", "consistent"], set(stress_eval.DECISIONS))

    def test_frozen_evaluation_and_review_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            run = Path(directory) / "pilot"
            pilot.run(run)
            before = (run / "models.json").read_bytes()
            result = stress_eval.evaluate(run)
            self.assertEqual(before, (run / "models.json").read_bytes())
            self.assertEqual(len(result["predictions"]), 30 * 3 * 6)
            rows = {(r["case_id"], r["marker"], r["method"]): r for r in result["predictions"]}
            self.assertEqual(len(rows), 30 * 3 * 6)
            for key, row in rows.items():
                if row["method"] == "Ctag + scope gate":
                    baseline = rows[key[0], key[1], "Ctag"]
                    expected = ("human_review" if baseline["prediction"] == "dismiss"
                                and baseline["scope_check"] == "unverified" else baseline["prediction"])
                    self.assertEqual(row["prediction"], expected)
            self.assertEqual(result["metrics"]["Always review"]["M0"]["human_review_overall"]["count"], 30)

    def test_published_counts_recompute_from_case_level_output(self):
        artifact = Path(__file__).parent / "docs" / "data" / "stress-run.json"
        data = json.loads(artifact.read_text(encoding="utf-8"))
        for method, markers in data["metrics"].items():
            for marker, expected in markers.items():
                rows = [r for r in data["predictions"] if r["method"] == method and r["marker"] == marker]
                self.assertEqual(pilot.summarize(rows), expected)


if __name__ == "__main__":
    unittest.main()
