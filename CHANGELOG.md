# Changelog

## Unreleased

<!-- Add user-facing changes here. -->

## [v1.15.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.15.0) · 2026-12-16

- Add the opt-in `--preview-fixes` flag to local policy review. It suggests removing an extra scope permission, adding missing scope or removing its exact approval, and locating syntax errors in malformed JSON.
- The preview leaves policy files untouched and preserves the check's exit code. With `--report`, suggestions appear under `suggested_fixes`.

### Preview and verify a policy edit

Run this example from the repository root at v1.15.0. It creates fictional policies in a temporary directory, previews the extra `demo-02` permission, and applies the suggested removal to that temporary file. The unrelated `demo-01` permission stays in place.

```sh
(
  set -eu
  demo_dir=$(mktemp -d)
  trap 'rm -rf "$demo_dir"' EXIT
  printf '%s\n' '{"added":[],"removed":[],"owner_changed":[]}' > "$demo_dir/approvals.json"
  printf '%s\n' '{"demo-01":["added"]}' > "$demo_dir/base-scope.json"
  printf '%s\n' '{"demo-01":["added"],"demo-02":["removed"]}' > "$demo_dir/proposed-scope.json"

  review_policy() {
    python3 policy-check/check.py \
      --base-approvals "$demo_dir/approvals.json" \
      --base-scope "$demo_dir/base-scope.json" \
      --proposed-approvals "$demo_dir/approvals.json" \
      --proposed-scope "$demo_dir/proposed-scope.json" \
      --mode strict "$@"
  }

  status=0
  review_policy --preview-fixes --report "$demo_dir/preview.json" || status=$?
  test "$status" -eq 3

  python3 - "$demo_dir" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
preview = json.loads((root / "preview.json").read_text())
fix, = preview["suggested_fixes"]
assert (fix["reason"], fix["site_id"], fix["change_type"]) == (
    "extra_permission", "demo-02", "removed",
)
assert fix["options"][0]["action"] == "remove_scope_permission"
scope_path = root / "proposed-scope.json"
scope = json.loads(scope_path.read_text())
scope["demo-02"].remove("removed")
assert scope["demo-01"] == ["added"]
scope_path.write_text(json.dumps(scope, indent=2) + "\n")
PY

  review_policy
)
```

The first check exits `3` and previews the removal. The final Strict check exits `0`.

## [v1.14.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.14.0) · 2026-12-16

- Run the policy checker locally to compare base and proposed approval and scope files. The terminal summary and optional JSON report use the same rules as the GitHub Action.
- Run in `warn` mode by default or choose `strict` to reject newly granted permissions without exact approvals.

### Local policy review example

Run these commands from a checkout of v1.14.0. The fictional proposal grants permission to remove `demo-02` without an exact removal approval.

```sh
demo_dir=$(mktemp -d)
printf '%s\n' '{"added":[],"removed":[],"owner_changed":[]}' > "$demo_dir/approvals.json"
printf '%s\n' '{}' > "$demo_dir/base-scope.json"
printf '%s\n' '{"demo-02":["removed"]}' > "$demo_dir/proposed-scope.json"

python3 policy-check/check.py \
  --base-approvals "$demo_dir/approvals.json" \
  --base-scope "$demo_dir/base-scope.json" \
  --proposed-approvals "$demo_dir/approvals.json" \
  --proposed-scope "$demo_dir/proposed-scope.json" \
  --mode warn --report "$demo_dir/warn-report.json"

python3 policy-check/check.py \
  --base-approvals "$demo_dir/approvals.json" \
  --base-scope "$demo_dir/base-scope.json" \
  --proposed-approvals "$demo_dir/approvals.json" \
  --proposed-scope "$demo_dir/proposed-scope.json" \
  --mode strict --report "$demo_dir/strict-report.json"
```

Warning mode exits with code `0` and reports `passed`. Strict mode exits with code `3` and reports `failed`. Both JSON files list `demo-02` and `removed` under `extra_permissions`.

## [v1.13.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.13.0) · 2026-12-15

- The reusable policy check exposes `exit-code`, the validator process's exit status, and `artifact-id`, the ID returned by the JSON report upload. A missing upload leaves `artifact-id` empty.
- Integration checks verify successful and failed policy cases, including downloading each report by artifact ID and using distinct artifact names on reruns.

Give the policy check an `id` such as `policy`. Later steps can read
`${{ steps.policy.outputs.exit-code }}` and pass
`${{ steps.policy.outputs.artifact-id }}` to the download action:

```yaml
- name: Download the policy report
  if: ${{ !cancelled() && steps.policy.outputs.artifact-id != '' }}
  uses: actions/download-artifact@37930b1c2abaa49bbe596cd826c3c89aef350131 # v7
  with:
    artifact-ids: ${{ steps.policy.outputs.artifact-id }}
```

The downloaded artifact contains `policy-report.json`. The condition lets
the download run after a policy failure when the report was uploaded.

## [v1.12.1](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.12.1) · 2026-12-15

- Report deeply nested or invalid Unicode policy JSON as invalid input instead of crashing.
- Write a JSON report and Actions summary when the reusable policy check receives an unsupported mode.
- Include base policy errors in the JSON report and identify when warning mode skipped the least-privilege comparison because the base scope was invalid.

## [v1.12.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.12.0) · 2026-12-15

- Add a reusable policy check action that validates approval and scope files, summarizes changes from the pull request base, and uploads `policy-report.json`.
- Choose `warn` to flag newly granted permissions without an exact approval or `strict` to fail the check. Missing scope permissions for exact approvals fail in either mode.

### GitHub Actions example

Add these steps to a job that has checked out the PR with `fetch-depth: 0`.
This example assumes both policies already exist on the base commit. For a brand-new policy, omit the corresponding base input.

```yaml
- name: Read policies from the PR base
  env:
    BASE_SHA: ${{ github.event.pull_request.base.sha }}
  run: |
    mkdir -p "$RUNNER_TEMP/base-policy"
    git show "$BASE_SHA:inventory/expected-changes.json" > "$RUNNER_TEMP/base-policy/approvals.json"
    git show "$BASE_SHA:inventory/approval-scope.json" > "$RUNNER_TEMP/base-policy/scope.json"

- name: Check handover policy
  uses: iamsamrz/network-inventory-validator/policy-check@v1.12.0
  with:
    base-approvals: ${{ runner.temp }}/base-policy/approvals.json
    base-scope: ${{ runner.temp }}/base-policy/scope.json
    proposed-approvals: inventory/expected-changes.json
    proposed-scope: inventory/approval-scope.json
    mode: warn
```

Set `mode: strict` to reject extra permissions. Download the
`handover-policy-report` artifact from the run summary to get
`policy-report.json`, including on a policy failure.

## [v1.11.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.11.0) · 2026-12-15

- Add optional approval scope by site ID and change type with the CLI flag `--approval-scope FILE` and the GitHub Action input `approval-scope`.
- Out-of-scope changes exit with code `3`, appear in annotations and the run summary, and are recorded under `approval_scope.violations` in the uploaded JSON report.
- Omitting the scope preserves the existing approval check.

### Approval scope example

Save this fictional policy as `inventory/approval-scope.json` and pass it to the action as `approval-scope: inventory/approval-scope.json`.

```json
{
  "demo-01": ["owner_changed"]
}
```

The transfer of `demo-01` from **Network Operations** to **Field Engineering** passes when it matches the approval JSON. Adding a transfer of `demo-02` from **Field Engineering** to **Security Operations** fails with exit code `3`, even if both transfers appear in the approval JSON. The action marks `inventory/proposed.csv:3` for `demo-02` and uploads `handover-report.json` with the reason `site_not_allowed`.

## [v1.10.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.10.0) · 2026-12-15

- The GitHub Action annotates each approval mismatch on the corresponding proposed CSV row. When a site is absent, it adds a file-level annotation. When the row is outside the pull request diff, the Actions run summary still shows its location.
- Approval mismatches still exit with code `3` and upload the full `handover-report.json` in the `handover-report` artifact.

### Wrong-owner example

The fictional approval file approves a transfer of `demo-01` to **Field Engineering**. Set the proposed owner to **Security Operations** on line 2 of `inventory/proposed.csv`. The pull request displays this annotation on the changed row:

> demo-01: approved: Field Engineering; proposed: Security Operations. inventory/proposed.csv:2

The check fails with exit code `3`. Download `handover-report` from the Actions run to see the unexpected transfer, the missing approved transfer, and the proposed row reference.

## [v1.9.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.9.0) · 2026-12-15

- Approval failure summaries show the proposed CSV path and first physical line for each affected site. If a site is absent, the summary identifies the file and reports its absence.
- JSON approval reports include `proposed_csv.path` and `proposed_csv.rows`. The row map uses site IDs as keys and records a line number or `null` for an absent site.
- Wrong-owner, missing-transfer, and absent-site cases fail with exit code `3` and upload `handover-report.json`.

## [v1.8.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.8.0) · 2026-12-15

- The GitHub Action shows approval differences in the run summary, with approved and proposed owners side by side for each affected site.
- An unexpected or missing change still fails the check with exit code `3` and uploads `handover-report.json`.

In the starter's wrong-owner example, the approved owner for `demo-01` is **Field Engineering** and the proposed owner is **Security Operations**. Both appear in the same summary row.

## [v1.7.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.7.0) · 2026-12-14

- Added a reusable GitHub Actions composite action. It takes a baseline CSV, a proposed CSV, and a reviewed approval JSON, then lists expected, unexpected, and missing change counts in the job summary.
- Exact approval matches pass. Unexpected or missing changes fail with exit code `3`. The full JSON report uploads even when the comparison fails.

Save this as `.github/workflows/handover-approvals.yml` in the repository with your inventories. Adjust the three input paths to match your repository.

```yaml
name: Check handover approvals

on:
  pull_request:
  workflow_dispatch:

permissions:
  contents: read

jobs:
  compare:
    runs-on: ubuntu-24.04
    steps:
      - name: Check out the inventories
        uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803 # v6
        with:
          persist-credentials: false

      - name: Verify handover approvals
        uses: iamsamrz/network-inventory-validator@v1.7.0
        with:
          baseline: inventory/baseline.csv
          proposed: inventory/proposed.csv
          expected-changes: inventory/expected-changes.json
```

Download the `handover-report` artifact from the workflow run. Set `artifact-name` to a distinct value when checking multiple inventory pairs in one run.

## [v1.6.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.6.0) · 2026-12-14

- Added `--draft-expected-changes` to compare two valid snapshots and write approval-file JSON to standard output. Invalid inputs produce diagnostics on standard error.
- The generated file contains `added`, `removed`, and `owner_changed` arrays and can be passed directly to `--expected-changes` after review.

Generate a draft with the fictional snapshots:

```sh
python3 validate_inventory.py examples/proposed.csv --baseline examples/valid.csv \
  --draft-expected-changes > expected-changes.draft.json
```

Review the draft against the handover plan. Then verify the proposed inventory using that file:

```sh
python3 validate_inventory.py examples/proposed.csv --baseline examples/valid.csv \
  --expected-changes expected-changes.draft.json --format json
```

The example reports three expected changes, zero unexpected changes, and zero missing changes. It exits with code `0`.

## [v1.5.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.5.0) · 2026-12-14

- Added `--expected-changes FILE` to check additions, removals, and owner transfers against an approval file.
- JSON reports group exact matches under `approval.expected`, unapproved changes under `approval.unexpected`, and approved changes that did not happen under `approval.missing`.
- With approvals enabled, an exact match exits with code `0`. An unexpected or missing change exits with `3`, an invalid inventory exits with `1`, and an invalid or unreadable approval file exits with `2`.

The [fictional approval file](https://github.com/iamsamrz/network-inventory-validator/blob/v1.5.0/examples/expected-changes.json) approves adding `demo-03`, removing `demo-02`, and transferring `demo-01` from Network Operations to Field Engineering.

```json
{
  "added": [{"site_id": "demo-03", "owner": "Network Operations"}],
  "removed": [{"site_id": "demo-02", "previous_owner": "Field Engineering"}],
  "owner_changed": [
    {"site_id": "demo-01", "previous_owner": "Network Operations", "owner": "Field Engineering"}
  ]
}
```

```sh
python3 validate_inventory.py examples/proposed.csv --baseline examples/valid.csv \
  --expected-changes examples/expected-changes.json --format json
```

The command reports three expected changes, zero unexpected changes, and zero missing changes. It exits with code `0`.

## [v1.4.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.4.0) · 2026-12-14

- Added `--format json` for validation and comparison reports on standard output.
- Every report contains `status` and an `issues` array. A valid comparison includes `changes.added`, `changes.removed`, and `changes.owner_changed`. Each change has a `site_id` and includes `owner`, `previous_owner`, or both as applicable.
- Exit codes are unchanged. Code `0` means successful validation or comparison, `1` means validation failed, `2` means a usage or input-read error, and `3` means a valid comparison found drift with `--fail-on-change`.

Try it with the fictional snapshots:

```sh
python3 validate_inventory.py examples/proposed.csv --baseline examples/valid.csv --fail-on-change --format json
```

The example emits `status: changed` with one entry in each change array and exits with code `3`.

## [v1.3.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.3.0) · 2026-12-14

- Added `--fail-on-change` so CI can detect inventory drift. The command prints the comparison report and exits with code `3` when both inventories are valid and differ. Matching inventories exit with code `0`.

Try it with the fictional snapshots:

```sh
python3 validate_inventory.py examples/proposed.csv --baseline examples/valid.csv --fail-on-change
```

The example reports one added site, one removed site, and one owner change. It exits with code `3`.

## [v1.2.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.2.0) · 2026-12-13

- Added a changelog linked from the README so users can find changes by release.
- Documented how contributors record user-facing changes and how maintainers prepare a versioned changelog section.
- Automated GitHub release publishing from version tags using the matching changelog section.

## [v1.1.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.1.0) · 2026-12-13

- Added `--baseline` to compare two validated inventory exports and report added sites, removed sites, and ownership changes.
- Added a fictional proposed inventory and tests for the comparison. Single-file validation continues to work as before.

## [v1.0.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.0.0) · 2026-12-13

- Released a dependency-free Python 3.9+ CLI that checks CSV inventories for duplicate site IDs, missing required values, and malformed rows.
- Included valid and invalid sample inventories and automated CLI tests on Python 3.9 and 3.14.
- Published the project under the MIT License.
