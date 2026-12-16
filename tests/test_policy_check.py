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

    def test_preview_scope_edits_make_strict_pass_without_changing_other_entries(self):
        base_scope = self.scope.with_name("base-scope.json")
        base_scope.write_text('{"demo-01":["added"],"demo-02":["owner_changed"]}', encoding="utf-8")
        approvals = {
            "added": [{"site_id": "demo-01", "owner": "Network Operations"}],
            "removed": [{"site_id": "demo-03", "previous_owner": "Field Engineering"}],
            "owner_changed": [],
        }
        scope = {"demo-01": ["added"], "demo-02": ["owner_changed", "removed"], "demo-03": []}
        self.approvals.write_text(json.dumps(approvals), encoding="utf-8")
        self.scope.write_text(json.dumps(scope), encoding="utf-8")
        originals = {path: path.read_bytes() for path in (self.approvals, self.scope, base_scope)}
        strict = ("--base-scope", str(base_scope), "--mode", "strict")

        preview, report = self.run_policy_check(*strict, "--preview-fixes")
        self.assertEqual(preview.returncode, 3, preview.stderr)
        self.assertEqual(originals, {path: path.read_bytes() for path in originals})
        missing, extra = report["suggested_fixes"]
        self.assertEqual((missing["reason"], missing["site_id"]), ("missing_scope", "demo-03"))
        self.assertEqual((extra["reason"], extra["site_id"]), ("extra_permission", "demo-02"))
        self.assertEqual(missing["options"][0], {
            "action": "add_scope_permission", "path": str(self.scope),
        })
        self.assertEqual(missing["options"][1], {
            "action": "remove_exact_approval", "path": str(self.approvals),
            "approval": approvals["removed"][0],
        })
        self.assertEqual(extra["options"], [{"action": "remove_scope_permission", "path": str(self.scope)}])
        self.assertIn("Suggested policy edits", self.summary.read_text(encoding="utf-8"))

        # Try each missing-scope choice independently, with the same extra permission removed.
        for keep_approval in (True, False):
            with self.subTest(keep_approval=keep_approval):
                edited_scope = json.loads(originals[self.scope])
                edited_approvals = json.loads(originals[self.approvals])
                edited_scope[extra["site_id"]].remove(extra["change_type"])
                if keep_approval:
                    edited_scope[missing["site_id"]].append(missing["change_type"])
                else:
                    edited_approvals[missing["change_type"]].remove(missing["options"][1]["approval"])
                self.scope.write_text(json.dumps(edited_scope), encoding="utf-8")
                self.approvals.write_text(json.dumps(edited_approvals), encoding="utf-8")
                passed, plain_report = self.run_policy_check(*strict)
                self.assertEqual(passed.returncode, 0, passed.stderr)
                self.assertNotIn("suggested_fixes", plain_report)
                self.assertEqual(edited_scope, {
                    "demo-01": ["added"], "demo-02": ["owner_changed"],
                    "demo-03": ["removed"] if keep_approval else [],
                })
                self.assertEqual(edited_approvals, {
                    **approvals, "removed": approvals["removed"] if keep_approval else [],
                })
                self.assertEqual(base_scope.read_bytes(), originals[base_scope])

    def test_preview_locates_malformed_json_and_manual_repair_passes_strict(self):
        self.approvals.write_text(
            '{"added":[{"site_id":"demo-01","owner":"Network Operations"}],'
            '"removed":[{"site_id":"demo-02","previous_owner":"Field Engineering"}],'
            '"owner_changed":[]}', encoding="utf-8",
        )
        malformed = '{\n  "demo-01": ["added"]\n  "demo-02": ["removed"]\n}\n'
        self.scope.write_text(malformed, encoding="utf-8")
        approvals = self.approvals.read_bytes()

        invalid, report = self.run_policy_check("--mode", "strict", "--preview-fixes")
        self.assertEqual(invalid.returncode, 2, invalid.stderr)
        self.assertEqual(self.scope.read_text(encoding="utf-8"), malformed)
        fix, = report["suggested_fixes"]
        diagnostic, = fix["options"]
        self.assertEqual((fix["reason"], diagnostic["action"]), ("invalid_policy", "repair_policy_file"))
        self.assertEqual(diagnostic["path"], str(self.scope))
        self.assertEqual((diagnostic["line"], diagnostic["column"]), (3, 3))

        lines = malformed.splitlines(keepends=True)
        lines[diagnostic["line"] - 2] = lines[diagnostic["line"] - 2].rstrip("\n") + ",\n"
        self.scope.write_text("".join(lines), encoding="utf-8")
        repaired, _ = self.run_policy_check("--mode", "strict")
        self.assertEqual(repaired.returncode, 0, repaired.stderr)
        self.assertEqual(json.loads(self.scope.read_text(encoding="utf-8")), {
            "demo-01": ["added"], "demo-02": ["removed"],
        })
        self.assertEqual(self.approvals.read_bytes(), approvals)

    def test_preview_rejects_a_report_that_would_overwrite_a_policy(self):
        original = self.approvals.read_bytes()
        alias = self.report
        os.link(self.approvals, alias)
        result = self.run_checker("--preview-fixes", "--report", str(alias))
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("separate path", result.stderr)
        self.assertEqual(self.approvals.read_bytes(), original)
