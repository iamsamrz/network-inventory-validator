import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InventoryCLITests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.inventory = Path(directory.name) / "inventory.csv"

    def run_cli(self, *paths):
        return subprocess.run(
            [sys.executable, str(ROOT / "validate_inventory.py"), *paths],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def check_csv(self, contents, status, message):
        self.inventory.write_bytes(contents.encode("utf-8"))
        result = self.run_cli(str(self.inventory))
        self.assertEqual(result.returncode, status, result.stderr)
        if status == 0:
            self.assertEqual(result.stdout.splitlines(), [message])
            self.assertEqual(result.stderr, "")
        else:
            self.assertEqual(result.stdout, "")
            self.assertIn(message, result.stderr)
        return result

    def test_valid_example(self):
        result = self.run_cli(str(ROOT / "examples" / "valid.csv"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["Inventory passed validation."])
        self.assertEqual(result.stderr, "")

    def test_invalid_example_reports_both_issues(self):
        result = self.run_cli(str(ROOT / "examples" / "invalid.csv"))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertEqual(
            result.stderr.splitlines(),
            [
                "Line 3: missing owner.",
                "Line 4: duplicate site ID 'demo-01' (first seen on line 2).",
            ],
        )

    def test_mixed_row_errors_are_reported_in_one_run(self):
        result = self.check_csv(
            "site_id,owner\na,Operations\nb,Operations,extra\na,\n,Engineering\n",
            1,
            "Line 3: field count does not match the header.",
        )
        self.assertEqual(
            result.stderr.splitlines(),
            [
                "Line 3: field count does not match the header.",
                "Line 4: duplicate site ID 'a' (first seen on line 2).",
                "Line 4: missing owner.",
                "Line 5: missing site ID.",
            ],
        )

    def test_bom_optional_columns_and_case_sensitive_ids(self):
        self.check_csv(
            '\ufeffsite_id,owner,site_name\r\nA,Ops,"Site, North"\r\na,Ops,South\r\n',
            0,
            "Inventory passed validation.",
        )

    def test_ids_are_trimmed_and_whitespace_only_fields_are_missing(self):
        result = self.check_csv(
            "site_id,owner\na,Ops\n a ,Ops\n   ,   \n",
            1,
            "Line 3: duplicate site ID 'a' (first seen on line 2).",
        )
        self.assertIn("Line 4: missing site ID.", result.stderr)
        self.assertIn("Line 4: missing owner.", result.stderr)

    def test_invalid_csv_structure(self):
        for contents, message in [
            ("site_id\na\n", "Missing required columns: owner."),
            ("site_id,owner,owner\n", "CSV contains duplicate column names."),
            ("site_id,owner\n", "Inventory has no records."),
            ("site_id,owner\na\n", "Line 2: field count does not match the header."),
            ("site_id,owner\na,Ops,extra\n", "Line 2: field count does not match the header."),
        ]:
            with self.subTest(contents=contents):
                self.check_csv(contents, 1, message)

    def test_unreadable_inputs(self):
        missing = self.run_cli(str(self.inventory))
        self.assertEqual(missing.returncode, 2)
        self.assertIn("Could not read inventory:", missing.stderr)
        self.check_csv('site_id,owner\na,"unterminated', 2, "Could not read inventory:")
        self.inventory.write_bytes(b"site_id,owner\na,\xff")
        invalid_encoding = self.run_cli(str(self.inventory))
        self.assertEqual(invalid_encoding.returncode, 2)
        self.assertIn("Could not read inventory:", invalid_encoding.stderr)

    def test_baseline_reports_added_removed_and_reassigned_sites(self):
        result = self.run_cli(
            str(ROOT / "examples" / "proposed.csv"), "--baseline",
            str(ROOT / "examples" / "valid.csv"),
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "Added 'demo-03' (owner: 'Network Operations')",
            "Removed 'demo-02' (previous owner: 'Field Engineering')",
            "Owner changed for 'demo-01': 'Network Operations' -> 'Field Engineering'",
        ])

    def test_baseline_ignores_optional_fields_and_owner_whitespace(self):
        self.inventory.write_text(
            "site_id,owner\ndemo-02, Field Engineering \ndemo-01, Network Operations \n",
            encoding="utf-8",
        )
        result = self.run_cli(
            str(self.inventory), "--baseline", str(ROOT / "examples" / "valid.csv")
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "No site or owner changes.")

    def test_comparison_rejects_invalid_inputs_without_reporting_changes(self):
        valid = str(ROOT / "examples" / "valid.csv")
        invalid = str(ROOT / "examples" / "invalid.csv")
        for proposed, baseline, label in [
            (invalid, valid, "Proposed inventory"),
            (valid, invalid, "Baseline inventory"),
        ]:
            with self.subTest(label=label):
                result = self.run_cli(proposed, "--baseline", baseline)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertIn(f"{label}: Line 3: missing owner.", result.stderr)

    def test_fail_on_change_preserves_report_and_distinguishes_invalid_input(self):
        baseline = str(ROOT / "examples" / "valid.csv")
        for filename, status in [("proposed.csv", 3), ("valid.csv", 0), ("invalid.csv", 1)]:
            with self.subTest(filename=filename):
                proposed = str(ROOT / "examples" / filename)
                default = self.run_cli(proposed, "--baseline", baseline)
                gated = self.run_cli(proposed, "--baseline", baseline, "--fail-on-change")
                self.assertEqual(gated.returncode, status, gated.stderr)
                self.assertEqual(gated.stdout, default.stdout)
                self.assertEqual(gated.stderr, default.stderr)

    def test_fail_on_change_requires_baseline(self):
        result = self.run_cli(str(ROOT / "examples" / "valid.csv"), "--fail-on-change")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--fail-on-change requires --baseline", result.stderr)

    def test_json_comparison_reports_structured_changes(self):
        baseline = str(ROOT / "examples" / "valid.csv")
        proposed = str(ROOT / "examples" / "proposed.csv")
        for options, expected_code in [([], 0), (["--fail-on-change"], 3)]:
            with self.subTest(options=options):
                result = self.run_cli(proposed, "--baseline", baseline, "--format", "json", *options)
                self.assertEqual(result.returncode, expected_code)
                self.assertEqual(result.stderr, "")
                self.assertEqual(json.loads(result.stdout), {
                    "status": "changed",
                    "issues": [],
                    "changes": {
                        "added": [{"site_id": "demo-03", "owner": "Network Operations"}],
                        "removed": [{"site_id": "demo-02", "previous_owner": "Field Engineering"}],
                        "owner_changed": [{
                            "site_id": "demo-01",
                            "previous_owner": "Network Operations",
                            "owner": "Field Engineering",
                        }],
                    },
                })

    def test_json_statuses_and_exit_codes(self):
        valid = str(ROOT / "examples" / "valid.csv")
        invalid = str(ROOT / "examples" / "invalid.csv")
        for arguments, code, status, issue in [
            ([valid], 0, "valid", None),
            ([valid, "--baseline", valid, "--fail-on-change"], 0, "unchanged", None),
            ([invalid, "--baseline", valid], 1, "invalid", "Proposed inventory: Line 3: missing owner."),
            ([valid, "--baseline", invalid], 1, "invalid", "Baseline inventory: Line 3: missing owner."),
            ([str(self.inventory)], 2, "error", "Could not read inventory:"),
        ]:
            with self.subTest(arguments=arguments):
                result = self.run_cli(*arguments, "--format", "json")
                self.assertEqual(result.returncode, code)
                self.assertEqual(result.stderr, "")
                report = json.loads(result.stdout)
                self.assertEqual(report["status"], status)
                if issue:
                    self.assertIn(issue, report["issues"][0])
                    self.assertNotIn("changes", report)
                else:
                    self.assertEqual(report["issues"], [])
                if status == "unchanged":
                    self.assertEqual(report["changes"], {"added": [], "removed": [], "owner_changed": []})

    def test_expected_changes_matches_exactly_and_reports_differences(self):
        baseline = str(ROOT / "examples" / "valid.csv")
        proposed = str(ROOT / "examples" / "proposed.csv")
        example = ROOT / "examples" / "expected-changes.json"
        expected = json.loads(example.read_text())
        options = ["--baseline", baseline, "--expected-changes", str(example)]
        matching = self.run_cli(proposed, *options, "--format", "json")
        self.assertEqual(matching.returncode, 0, matching.stderr)
        self.assertEqual(json.loads(matching.stdout)["approval"], {
            "expected": expected,
            "unexpected": {kind: [] for kind in expected},
            "missing": {kind: [] for kind in expected},
        })

        self.inventory.write_text("site_id,owner\ndemo-01,Other\ndemo-03,Network Operations\n")
        mismatch = self.run_cli(str(self.inventory), *options, "--format", "json")
        self.assertEqual(mismatch.returncode, 3)
        approval = json.loads(mismatch.stdout)["approval"]
        self.assertEqual(approval["expected"]["added"], expected["added"])
        self.assertEqual(approval["expected"]["removed"], expected["removed"])
        self.assertEqual(approval["missing"]["owner_changed"], expected["owner_changed"])
        self.assertEqual(approval["unexpected"]["owner_changed"], [{
            "site_id": "demo-01", "previous_owner": "Network Operations", "owner": "Other",
        }])

        unchanged = self.run_cli(baseline, *options, "--format", "json")
        self.assertEqual(unchanged.returncode, 3)
        report = json.loads(unchanged.stdout)
        self.assertEqual(report["status"], "unchanged")
        self.assertEqual(report["approval"]["missing"], expected)

        text = self.run_cli(proposed, *options)
        self.assertEqual(text.returncode, 0)
        self.assertIn("Expected changes", text.stdout)
        self.assertIn("Unexpected changes\n(none)", text.stdout)
        self.assertIn("Missing changes\n(none)", text.stdout)

        invalid = self.run_cli(str(ROOT / "examples" / "invalid.csv"), *options, "--format", "json")
        self.assertEqual(invalid.returncode, 1)
        self.assertEqual(json.loads(invalid.stdout)["status"], "invalid")

    def test_approval_report_references_proposed_csv_record_start_or_absence(self):
        baseline = ROOT / "examples" / "valid.csv"
        approvals = ROOT / "examples" / "expected-changes.json"
        for proposed_record, expected_row in (
            ('demo-01,Other,"line one\nline two"\n', 4),
            ('demo-01,Network Operations,Site A\n', 4),
            ("", None),
        ):
            with self.subTest(proposed_record=proposed_record):
                self.inventory.write_text(
                    "site_id,owner,site_name\ndemo-03,Network Operations,Site C\n\n"
                    + proposed_record,
                    encoding="utf-8",
                )
                result = self.run_cli(
                    str(self.inventory), "--baseline", str(baseline),
                    "--expected-changes", str(approvals), "--format", "json",
                )
                self.assertEqual(result.returncode, 3, result.stderr)
                self.assertEqual(json.loads(result.stdout)["proposed_csv"], {
                    "path": str(self.inventory), "rows": {"demo-01": expected_row},
                })

    def test_invalid_expected_changes_file_exits_with_input_error(self):
        snapshot = str(ROOT / "examples" / "valid.csv")
        empty = {"added": [], "removed": [], "owner_changed": []}
        for contents, issue in [
            ("{", "Invalid expected-changes file"),
            ('{"added":[],"added":[]}', "duplicate JSON key"),
            ("[]", "expected an object"),
            (json.dumps({"added": [], "removed": []}), "expected an object"),
            (json.dumps({**empty, "added": {}}), "must be an array"),
            (json.dumps({**empty, "added": [1]}), "must have these fields"),
            (json.dumps({**empty, "added": [{"site_id": "s", "owner": " "}]}), "nonempty strings"),
            (json.dumps({**empty, "added": [
                {"site_id": "s", "owner": "Ops"},
                {"site_id": " s ", "owner": "Field"},
            ]}), "multiple approved changes"),
            (json.dumps({**empty, "owner_changed": [
                {"site_id": "s", "owner": "Ops", "previous_owner": "Ops"},
            ]}), "different owners"),
        ]:
            with self.subTest(contents=contents):
                self.inventory.write_text(contents)
                result = self.run_cli(snapshot, "--baseline", snapshot, "--format", "json",
                                      "--expected-changes", str(self.inventory))
                self.assertEqual(result.returncode, 2)
                report = json.loads(result.stdout)
                self.assertEqual(report["status"], "error")
                self.assertIn(issue, report["issues"][0])

        self.inventory.unlink()
        missing = self.run_cli(snapshot, "--baseline", snapshot, "--expected-changes", str(self.inventory))
        self.assertEqual(missing.returncode, 2)
        self.assertIn("Invalid expected-changes file", missing.stderr)

    def test_approval_scope_enforces_site_and_change_type_even_with_exact_approval(self):
        baseline = self.inventory.with_name("baseline.csv")
        baseline.write_text("site_id,owner\ndemo-01,Previous\ndemo-02,Previous\n")
        approval = self.inventory.with_name("approval.json")
        scope = self.inventory.with_name("scope.json")
        scope.write_text('{"demo-01":["owner_changed"],"demo-03":["owner_changed"]}')
        options = [
            str(self.inventory), "--baseline", str(baseline),
            "--expected-changes", str(approval), "--approval-scope", str(scope),
        ]
        for other_rows, expected in [
            ("demo-02,Previous\n", []),
            ("demo-02,New\ndemo-03,New\n", [
                {"site_id": "demo-03", "change_type": "added", "reason": "change_type_not_allowed"},
                {"site_id": "demo-02", "change_type": "owner_changed", "reason": "site_not_allowed"},
            ]),
        ]:
            with self.subTest(violations=expected):
                self.inventory.write_text("site_id,owner\ndemo-01,New\n" + other_rows)
                draft = self.run_cli(*options[:3], "--draft-expected-changes")
                self.assertEqual(draft.returncode, 0, draft.stderr)
                approval.write_text(draft.stdout)
                result = self.run_cli(*options, "--format", "json")
                self.assertEqual(result.returncode, 3 if expected else 0, result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual(report["approval_scope"]["violations"], expected)
                self.assertEqual(report["proposed_csv"]["rows"], {"demo-02": 3, "demo-03": 4} if expected else {})
                self.assertFalse(any(report["approval"]["unexpected"].values()))
                if expected:
                    text = self.run_cli(*options)
                    self.assertIn("Outside approval scope: demo-02", text.stdout)

    def test_approval_scope_rejects_invalid_policies(self):
        baseline = str(ROOT / "examples" / "valid.csv")
        proposed = str(ROOT / "examples" / "proposed.csv")
        approval = str(ROOT / "examples" / "expected-changes.json")
        options = [proposed, "--baseline", baseline, "--approval-scope", str(self.inventory)]
        self.assertEqual(self.run_cli(*options).returncode, 2)
        for policy in ["[]", '{" ":[]}', '{"demo-01":true}', '{"demo-01":[[]]}',
                       '{"demo-01":["transfer"]}', '{"demo-01":["removed","removed"]}',
                       '{"demo-01":[],"demo-01":[]}']:
            with self.subTest(policy=policy):
                self.inventory.write_text(policy)
                result = self.run_cli(*options, "--expected-changes", approval, "--format", "json")
                self.assertEqual(result.returncode, 2)
                self.assertIn("Invalid approval-scope file", json.loads(result.stdout)["issues"][0])

    def test_expected_changes_rejects_incompatible_usage(self):
        snapshot = str(ROOT / "examples" / "valid.csv")
        options = ["--expected-changes", str(ROOT / "examples" / "expected-changes.json")]
        missing_baseline = self.run_cli(snapshot, *options)
        self.assertEqual(missing_baseline.returncode, 2)
        self.assertIn("--expected-changes requires --baseline", missing_baseline.stderr)
        conflicting = self.run_cli(snapshot, "--baseline", snapshot, "--fail-on-change", *options)
        self.assertEqual(conflicting.returncode, 2)

    def test_draft_expected_changes_round_trips_through_approval_check(self):
        baseline = str(ROOT / "examples" / "valid.csv")
        proposed = str(ROOT / "examples" / "proposed.csv")
        example = json.loads((ROOT / "examples" / "expected-changes.json").read_text())
        for snapshot, expected in [
            (proposed, example),
            (baseline, {kind: [] for kind in example}),
        ]:
            with self.subTest(snapshot=snapshot):
                options = [snapshot, "--baseline", baseline]
                draft = self.run_cli(*options, "--draft-expected-changes")
                self.assertEqual(draft.returncode, 0, draft.stderr)
                self.assertEqual(draft.stderr, "")
                self.assertEqual(json.loads(draft.stdout), expected)

                self.inventory.write_text(draft.stdout, encoding="utf-8")
                check = self.run_cli(
                    *options, "--expected-changes", str(self.inventory), "--format", "json",
                )
                self.assertEqual(check.returncode, 0, check.stderr)
                approval = json.loads(check.stdout)["approval"]
                self.assertEqual(approval["expected"], expected)
                self.assertFalse(any(approval["unexpected"].values()))
                self.assertFalse(any(approval["missing"].values()))

    def test_draft_errors_keep_standard_output_empty(self):
        baseline = str(ROOT / "examples" / "valid.csv")
        invalid = str(ROOT / "examples" / "invalid.csv")
        for proposed, previous, code, diagnostic in [
            (invalid, baseline, 1, "Proposed inventory:"),
            (baseline, invalid, 1, "Baseline inventory:"),
            (str(self.inventory), baseline, 2, "Could not read inventory:"),
        ]:
            with self.subTest(proposed=proposed, baseline=previous):
                result = self.run_cli(proposed, "--baseline", previous,
                                      "--draft-expected-changes", "--format", "json")
                self.assertEqual(result.returncode, code)
                self.assertEqual(result.stdout, "")
                self.assertIn(diagnostic, result.stderr)

    def test_draft_expected_changes_rejects_incompatible_usage(self):
        baseline = str(ROOT / "examples" / "valid.csv")
        draft = [baseline, "--draft-expected-changes"]
        result = self.run_cli(*draft)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--draft-expected-changes requires --baseline", result.stderr)
        for gate in [["--fail-on-change"], ["--expected-changes", str(self.inventory)]]:
            with self.subTest(gate=gate):
                result = self.run_cli(*draft, "--baseline", baseline, *gate)
                self.assertEqual(result.returncode, 2)
                self.assertIn("not allowed with argument", result.stderr)

    def test_missing_argument(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage:", result.stderr)

    def run_handover_check(self, *paths):
        report = self.inventory.with_name("handover-report.txt")
        return subprocess.run(
            ["sh", str(ROOT / "examples" / "handover-check.sh"), *paths, str(report)],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_handover_check_prints_example_changes(self):
        result = self.run_handover_check(
            str(ROOT / "examples" / "proposed.csv"), str(ROOT / "examples" / "valid.csv")
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 3)
        self.assertEqual(result.stderr, "")

    def test_handover_check_preserves_validation_exit_status(self):
        result = self.run_handover_check(
            str(ROOT / "examples" / "invalid.csv"), str(ROOT / "examples" / "valid.csv")
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, "")
        self.assertIn("Proposed inventory: Line 3: missing owner.", result.stderr)
        self.assertIn("failed with exit code 1", result.stderr)


if __name__ == "__main__":
    unittest.main()
