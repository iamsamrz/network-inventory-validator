import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PolicyCheckTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.approvals = root / "approvals.json"
        self.scope = root / "scope.json"
        self.report = root / "report.json"
        self.summary = root / "summary.md"
        self.approvals.write_text('{"added":[],"removed":[],"owner_changed":[]}', encoding="utf-8")
        self.scope.write_text("{}", encoding="utf-8")

    def run_checker(self, *options, summary_path=None):
        env = os.environ.copy()
        env.pop("GITHUB_STEP_SUMMARY", None)
        if summary_path is not None:
            env["GITHUB_STEP_SUMMARY"] = str(summary_path)
        return subprocess.run(
            [
                sys.executable, "-I", str(ROOT / "policy-check" / "check.py"),
                "--proposed-approvals", str(self.approvals),
                "--proposed-scope", str(self.scope), *options,
            ],
            env=env,
            capture_output=True, text=True, timeout=10,
        )

    def run_policy_check(self, *options):
        result = self.run_checker("--report", str(self.report), *options, summary_path=self.summary)
        return result, json.loads(self.report.read_text(encoding="utf-8"))

    def test_local_review_warns_without_requiring_report_or_actions_environment(self):
        self.scope.write_text('{"demo-02":["removed"]}', encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Least-privilege warning", result.stdout)
        self.assertIn("| demo-02 | removed |", result.stdout)
        self.assertIn("Warning:", result.stderr)
        self.assertNotIn("::warning", result.stdout)
        self.assertFalse(self.report.exists())

    def test_local_strict_review_matches_actions_report(self):
        self.scope.write_text('{"demo-02":["removed"]}', encoding="utf-8")
        local = self.run_checker("--mode", "strict", "--report", str(self.report))
        local_report = json.loads(self.report.read_text(encoding="utf-8"))
        actions, actions_report = self.run_policy_check("--mode", "strict")
        self.assertEqual(local.returncode, 3, local.stderr)
        self.assertEqual(actions.returncode, 3, actions.stderr)
        self.assertEqual(local_report, actions_report)
        self.assertTrue(local.stdout.endswith(self.summary.read_text(encoding="utf-8")))

    def test_local_review_reports_invalid_input_and_output_errors(self):
        self.scope.write_text("[]", encoding="utf-8")
        invalid = self.run_checker("--report", str(self.report))
        self.assertEqual(invalid.returncode, 2, invalid.stderr)
        self.assertIn("Invalid policy", invalid.stdout)
        self.assertEqual(json.loads(self.report.read_text(encoding="utf-8"))["status"], "invalid")
        unwritable = self.run_checker("--report", str(self.report / "policy-report.json"))
        self.assertEqual(unwritable.returncode, 2, unwritable.stderr)
        self.assertIn("Could not write policy check output", unwritable.stderr)

    def test_invalid_mode_writes_report_and_summary(self):
        result, report = self.run_policy_check("--mode", "typo")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(report["status"], "invalid")
        self.assertIn("expected warn or strict", report["issues"][0])
        self.assertIn("Invalid policy check configuration", self.summary.read_text(encoding="utf-8"))

    def test_invalid_policy_writes_report_without_traceback(self):
        for path, contents, diagnostic in [
            (self.scope, r'{"\ud800":["added"]}', "surrogates not allowed"),
            (self.scope, "[" * 1500 + "0" + "]" * 1500, "nested too deeply|expected an object"),
            (self.approvals, r'{"added":[{"site_id":"demo-01","owner":"\ud800"}],'
             r'"removed":[],"owner_changed":[]}', "surrogates not allowed"),
        ]:
            with self.subTest(path=path.name, diagnostic=diagnostic):
                original = path.read_text(encoding="utf-8")
                path.write_text(contents, encoding="utf-8")
                result, report = self.run_policy_check()
                path.write_text(original, encoding="utf-8")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(report["status"], "invalid")
                self.assertRegex(report["issues"][0], diagnostic)
                self.assertNotIn("Traceback", result.stderr)

    def test_invalid_base_scope_is_explicit_in_report(self):
        base_scope = self.scope.with_name("base-scope.json")
        base_scope.write_text("[]", encoding="utf-8")
        self.scope.write_text('{"demo-02":["removed"]}', encoding="utf-8")
        warning, report = self.run_policy_check("--base-scope", str(base_scope))
        self.assertEqual(warning.returncode, 0, warning.stderr)
        self.assertFalse(report["least_privilege_evaluated"])
        self.assertIn("mapping site IDs", report["base_issues"]["scope"])
        strict, report = self.run_policy_check("--base-scope", str(base_scope), "--mode", "strict")
        self.assertEqual(strict.returncode, 3, strict.stderr)
        self.assertEqual(report["extra_permissions"], [{"site_id": "demo-02", "change_type": "removed"}])
