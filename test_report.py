"""End-to-end verification and rendering checks for the Kryptos dashboard."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import pilot
import report


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run_path = Path(self.tmp.name) / "run"
        pilot.run(self.run_path)

    def test_cli_builds_offline_dashboard(self):
        call = subprocess.run(
            [sys.executable, str(Path(report.__file__).resolve()), str(self.run_path)],
            capture_output=True, text=True, check=True,
        )
        html = (self.run_path / "report.html").read_text(encoding="utf-8")
        self.assertIn("Verified all 9 artifacts", call.stdout)
        self.assertIn("Evidence-shift holdout", html)
        self.assertIn("False dismissals", html)
        self.assertIn("9 artifact checksums verified", html)
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("https://", html.lower())
        self.assertEqual(html.count("<article>"), 6)

    def test_changed_metrics_fail_validation(self):
        (self.run_path / "metrics.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
            report.read_verified(self.run_path)

    def test_incomplete_manifest_fails_validation(self):
        manifest = self.run_path / "manifest.json"
        data = json.loads(manifest.read_text())
        data["sha256"].pop("audit.json")
        manifest.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "manifest file set"):
            report.read_verified(self.run_path)

    def test_undefined_and_invalid_ratios(self):
        self.assertEqual(report.display_ratio({"count": 0, "denominator": 0, "rate": None}), ("N/A", 0))
        with self.assertRaisesRegex(ValueError, "Inconsistent"):
            report.display_ratio({"count": 1, "denominator": 2, "rate": 0})


if __name__ == "__main__":
    unittest.main()
