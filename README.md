# Network Inventory Validator

[![Tests](https://github.com/iamsamrz/network-inventory-validator/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/iamsamrz/network-inventory-validator/actions/workflows/tests.yml) [![Latest release](https://img.shields.io/github/v/release/iamsamrz/network-inventory-validator?label=latest%20release)](https://github.com/iamsamrz/network-inventory-validator/releases/latest) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/iamsamrz/network-inventory-validator/blob/main/LICENSE) [![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](https://github.com/iamsamrz/network-inventory-validator#quick-start) [![Branch coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fiamsamrz%2Fnetwork-inventory-validator%2Fcoverage-badge%2Fcoverage-badge.json&cacheSeconds=300)](https://github.com/iamsamrz/network-inventory-validator/actions/workflows/tests.yml?query=branch%3Amain)

A Python command-line tool that checks a site inventory before it goes to network operations. It catches duplicate site IDs, missing owners, and malformed rows in CSV exports.

[Try the live demo](https://www.samzemeer.com/#handover-demo) · [Try the policy fix sample](https://www.samzemeer.com/?policy-sample=extra-permission#policy-review) · [Add the GitHub Action](#use-the-reusable-handover-action) · [Check approval policy changes](#reuse-the-policy-only-check) · [Try the starter repository](https://github.com/iamsamrz/inventory-handover-starter)

See the [changelog](CHANGELOG.md) for changes by release.

## Quick start

Requires Python 3.9 or later. There are no third-party dependencies.

```sh
python3 validate_inventory.py examples/valid.csv
python3 validate_inventory.py examples/invalid.csv
```

The second command reports the missing owner on line 3 and the duplicate site ID on line 4. Both sample inventories use fictional sites.

## Compare handover inventories

[Try the interactive handover demo](https://www.samzemeer.com/#handover-demo) in your browser.

Compare a proposed export with a baseline to see which sites were added, removed, or reassigned to another owner. Both files must pass validation before the tool reports any changes.

```sh
python3 validate_inventory.py examples/proposed.csv --baseline examples/valid.csv
```

The fictional example shows one addition, one removal, and one ownership change. Comparison uses only site IDs and owners. By default, a valid comparison exits with code `0` even when it finds changes.

Add `--fail-on-change` to make automation detect inventory drift by exit status. The comparison still prints the usual report.

```sh
python3 validate_inventory.py examples/proposed.csv --baseline examples/valid.csv --fail-on-change
```

This example exits with code `3` because the fictional snapshots differ.

The emphasis on maintaining an accurate OT inventory draws on [NIST SP 800-82 Rev. 3, Guide to Operational Technology Security](https://csrc.nist.gov/pubs/sp/800/82/r3/final).

### JSON reports

Pass `--format json` to write a single JSON object to standard output. The
existing exit codes apply. Command-line usage errors still go to standard error.

```sh
python3 validate_inventory.py examples/proposed.csv --baseline examples/valid.csv --format json
```

Every report has a `status` and an `issues` array. Successful comparisons use
`changed` or `unchanged` and include `changes.added`, `changes.removed`, and
`changes.owner_changed` arrays. Each change identifies the `site_id` and
includes `owner`, `previous_owner`, or both as applicable. Single-file success
uses `valid`. Invalid and unreadable inputs use `invalid` and `error`,
respectively, with diagnostic messages in `issues`.

### Verify approved handover changes

Pass `--expected-changes FILE` with `--baseline` to compare the actual
changes against an approval file. Use the same `added`, `removed`, and
`owner_changed` arrays as in the JSON comparison report. Keep all three
arrays, using `[]` when no changes of that type were approved.

```sh
python3 validate_inventory.py examples/proposed.csv --baseline examples/valid.csv \
  --expected-changes examples/expected-changes.json --format json
```

The [fictional approval file](examples/expected-changes.json) matches all
three changes in the proposed snapshot. In the JSON report,
`approval.expected` lists exact matches, `approval.unexpected` lists actual
changes outside the approval, and `approval.missing` lists approved changes
that did not occur. Each group uses the same three change arrays. A site
transferred to the wrong owner appears in both `unexpected` and `missing`.

An exact match exits with code `0`. An unexpected or missing change exits
with `3`. Invalid inventories exit with `1`, and an unreadable or invalid
approval file exits with `2`. Choose either `--expected-changes` or
`--fail-on-change` for a given comparison.

### Limit approvals to a handover scope

Pass `--approval-scope FILE` with `--expected-changes` to enforce a separate
allowlist. The [fictional scope](examples/approval-scope.json) permits only an
ownership transfer for `demo-01`. The approval file must still match the actual
transfer, including both owners.

```json
{
  "demo-01": ["owner_changed"]
}
```

Each key is a case-sensitive site ID. Allowed change types are `added`,
`removed`, and `owner_changed`. An empty object allows no changes. A change
outside the policy exits with code `3` even if it matches the approval file.
With JSON output, `approval_scope.violations` provides the site ID, change type,
and reason. An invalid policy exits with code `2`.

To enable scope in the workflow below, add the optional
`approval-scope: inventory/approval-scope.json` input. The action
annotates the affected CSV row when present and uploads the JSON report.

### Use approvals from the PR base commit

The starter repository includes an opt-in
[base-approved handover workflow](https://github.com/iamsamrz/inventory-handover-starter/blob/main/.github/workflows/base-approved-handover.yml).
Apply the `base-approved-handover` label to an inventory pull request to run
the check. The workflow reads the baseline CSV, approval JSON, and scope
policy from the PR's base commit and the proposed CSV from the PR head.

A policy-only PR changes only `inventory/expected-changes.json`,
`inventory/approval-scope.json`, or both. The starter's regular handover
workflow validates both policy files on that PR. A PR that also changes
inventory still runs the full comparison against the expected changes.

On a policy-only PR, open the Actions run summary to see which exact approvals
and scope permissions were added or removed relative to the PR base. These are
listed separately so reviewers can see the approved transfer and the change
types the scope permits for that site.

For example, a PR can add an exact approval to transfer `demo-02` from
**Field Engineering** to **Security Operations** and add the `owner_changed`
permission for `demo-02`. The
[example run summary](https://github.com/iamsamrz/inventory-handover-starter/actions/runs/49678239519)
shows one addition under **Exact approvals** and another under **Scope
permissions**.

The starter also checks that every exact approval in a policy-only PR has
a matching site ID and change type in the scope. If the approval JSON lists
a `demo-02` ownership transfer but the scope omits `owner_changed` for
`demo-02`, the check fails. The
[missing-scope example run](https://github.com/iamsamrz/inventory-handover-starter/actions/runs/49679359356)
lists `demo-02` and `owner_changed` under **Policy consistency**. Add the
matching permission if the transfer is in scope, or remove the approval
if it should stay outside the scope.

The **Least-privilege warning** lists newly granted scope permissions that
have no matching exact approval. In the
[extra-permission example](https://github.com/iamsamrz/inventory-handover-starter/actions/runs/49680080814),
the PR approves the `demo-02` ownership transfer and grants both
`owner_changed` and `removed`. The extra `removed` permission produces a
warning, and the check passes. Omitting `owner_changed` for the approved
transfer still fails the **Policy consistency** check, as shown in the
missing-scope example above.

To enforce **strict scope** for a policy-only PR, apply the
`strict-handover-scope` label. To opt in for all policy-only PRs, set the
repository Actions variable `HANDOVER_STRICT_SCOPE` to `true`. Warning
mode is the default. The same extra `removed` permission for `demo-02`
[passes in warning mode](https://github.com/iamsamrz/inventory-handover-starter/actions/runs/49680894820)
and [fails in strict mode](https://github.com/iamsamrz/inventory-handover-starter/actions/runs/49680953309).
An exact approval that lacks a matching scope permission fails in either mode.

Review and merge the policy-only PR first. Then open or update the inventory
PR against the updated base branch and apply the `base-approved-handover` label.
The base-approved job skips PRs without the label.

### Reuse the policy-only check

Add this workflow as `.github/workflows/handover-policy.yml` to validate
changes to the starter's approval and scope files. The checkout includes the
history needed to read both policy files from the exact PR base commit. The
proposed policy files come from the checked-out PR. This workflow checks
policy files alongside any existing inventory comparison.

```yaml
name: Check handover policy
on:
  pull_request:
    paths:
      - inventory/expected-changes.json
      - inventory/approval-scope.json
permissions:
  contents: read
jobs:
  policy:
    runs-on: ubuntu-24.04
    steps:
      - name: Check out the PR
        uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803 # v6
        with:
          fetch-depth: 0
          persist-credentials: false
      - name: Read policies from the PR base
        env:
          BASE_SHA: ${{ github.event.pull_request.base.sha }}
        run: |
          mkdir -p "$RUNNER_TEMP/base-policy"
          git show "$BASE_SHA:inventory/expected-changes.json" > "$RUNNER_TEMP/base-policy/approvals.json"
          git show "$BASE_SHA:inventory/approval-scope.json" > "$RUNNER_TEMP/base-policy/scope.json"
      - name: Check handover policy
        id: policy
        uses: iamsamrz/network-inventory-validator/policy-check@27b7ae820a46129fbbba19df44a48caaeab4c055 # v1.15.0
        with:
          base-approvals: ${{ runner.temp }}/base-policy/approvals.json
          base-scope: ${{ runner.temp }}/base-policy/scope.json
          proposed-approvals: inventory/expected-changes.json
          proposed-scope: inventory/approval-scope.json
          mode: warn
      - name: Show the policy exit code
        if: ${{ !cancelled() && steps.policy.outputs.exit-code != '' }}
        env:
          POLICY_EXIT_CODE: ${{ steps.policy.outputs.exit-code }}
        run: printf 'Policy exit code is %s\n' "$POLICY_EXIT_CODE"
      - name: Download the policy report
        if: ${{ !cancelled() && steps.policy.outputs.artifact-id != '' }}
        uses: actions/download-artifact@37930b1c2abaa49bbe596cd826c3c89aef350131 # v7
        with:
          artifact-ids: ${{ steps.policy.outputs.artifact-id }}
          path: policy-report
```

This example assumes both policies already exist on the base branch. For a
new policy file, omit its base input and the corresponding `git show` line.

With `mode: warn`, newly granted permissions without an exact approval show
up as warnings. Set `mode: strict` to make them fail the check. Missing scope
permissions for exact approvals fail in both modes.

The following steps print `exit-code` and download the uploaded report
by `artifact-id` to `policy-report/policy-report.json`. They can run after
a policy failure while the policy step retains its original result.
You can also download **handover-policy-report** from the run's **Artifacts**.

The [verified v1.13.0 starter run](https://github.com/iamsamrz/inventory-handover-starter/actions/runs/49695111676)
used both outputs to confirm a strict-mode pass and download the
`demo-02` removal report.
[Warning-mode example](https://github.com/iamsamrz/inventory-handover-starter/actions/runs/49806800995) ·
[Strict-mode example](https://github.com/iamsamrz/inventory-handover-starter/actions/runs/49806889527)

### Review policy changes locally

Run these commands from a checkout of v1.15.0. The fictional proposal grants permission to remove `demo-02` without an exact removal approval.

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

#### Preview policy fixes

[Open the sample in My policy files](https://www.samzemeer.com/?policy-sample=extra-permission#policy-review) to run Strict with fictional data. Choose **Remove extra permissions and rerun**, then **Download edited scope**.

Add `--preview-fixes` to either local command above.
The preview leaves all four policy files untouched and keeps the same validation
exit code. If you pass `--report`, use a separate output path. The JSON report
includes a `suggested_fixes` array only when the flag is enabled.

- For an extra permission, remove only the listed change type from that site's
  scope entry.
- For missing scope, add the matching permission if the change is intended or
  remove the listed exact approval if it is not.
- For malformed JSON, correct the reported file at the parser's line and column.
  Review the surrounding JSON before editing it.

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

### Draft an approval file

Use `--draft-expected-changes` to generate approval JSON from two valid
snapshots. It always writes JSON to standard output, with empty arrays for
change types that did not occur. Invalid inventory rows exit with code `1`,
and unreadable files or malformed CSV exit with code `2`. Diagnostics go to
standard error so a failed comparison produces no draft JSON.

```sh
python3 validate_inventory.py examples/proposed.csv --baseline examples/valid.csv \
  --draft-expected-changes > expected-changes.draft.json
```

Review the draft against the handover plan before saving it as an approval
file. To test the fictional example, pass the generated file straight to the
approval check:

```sh
python3 validate_inventory.py examples/proposed.csv --baseline examples/valid.csv \
  --expected-changes expected-changes.draft.json --format json
```

The example exits with code `0` and reports three expected changes. Drafting
requires `--baseline` and runs separately from the two comparison gates.

### Use the reusable handover action

Save this as `.github/workflows/handover-approvals.yml` in the repository
that contains your inventories and reviewed approval JSON. Adjust the three
paths to match your repository. The example uses an Ubuntu runner with
`python3` and `jq`.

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
        uses: iamsamrz/network-inventory-validator@fb96b4e5279cc6f595a5e7ec71fd31397b519447 # v1.11.0
        with:
          baseline: inventory/baseline.csv
          proposed: inventory/proposed.csv
          expected-changes: inventory/expected-changes.json
```

The action shows expected, unexpected, and missing counts in the job
summary. For a mismatch, the summary shows the approved and proposed owners
and shows each affected site with a proposed CSV reference such as
`inventory/proposed.csv:2`. It says when a site is absent from the proposed CSV. The action annotates
changed rows in the pull request and reports absent sites at file level. The
run summary gives the location even when a row falls outside the diff.
An unexpected or missing change fails the step with exit code
`3`. The `handover-report` artifact contains the full JSON report even
when the approval check fails. Set `artifact-name` to a distinct value if
the same run checks several inventory pairs.

### Verify approvals in GitHub Actions

Save this workflow as `.github/workflows/inventory-drift.yml` in the repository
that contains your CSV files. Replace the paths to the snapshots and the
approval file with the ones used by your repository. Review approval changes
with the baseline and proposed inventories.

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

      - name: Check out Network Inventory Validator
        uses: actions/checkout@d23441a48e516b6c34aea4fa41551a30e30af803 # v6
        with:
          repository: iamsamrz/network-inventory-validator
          ref: 9236144229b298f7e167a67cdde996f7d15407a9 # v1.6.0
          path: .inventory-validator
          persist-credentials: false

      - name: Compare the snapshots
        run: |
          python3 .inventory-validator/validate_inventory.py \
            inventory/proposed.csv --baseline inventory/baseline.csv \
            --expected-changes inventory/expected-changes.json --format json > handover-report.json

      - name: Summarize the approval check
        if: ${{ always() && hashFiles('handover-report.json') != '' }}
        run: |
          jq -r '
            if has("approval") then
              .approval as $a |
              "Expected changes: \($a.expected | map(length) | add)",
              "Unexpected changes: \($a.unexpected | map(length) | add)",
              "Missing changes: \($a.missing | map(length) | add)"
            else
              "Comparison status: \(.status)"
            end
          ' handover-report.json >> "$GITHUB_STEP_SUMMARY"

      - name: Upload the handover report
        if: ${{ always() && hashFiles('handover-report.json') != '' }}
        uses: actions/upload-artifact@b7c566a772e6b6bfb58ed0dc250532a479d7789f # v7
        with:
          name: handover-report
          path: handover-report.json
```

The workflow summary counts expected, unexpected, and missing changes. An
unexpected or missing change fails the check with exit code `3`. Download
`handover-report` from the run to see the exact entries or input diagnostics.
The workflow pins the validator to the v1.6.0 release commit.

## CSV format

Use a UTF-8 CSV with a header row containing `site_id` and `owner`. Optional columns such as `site_name` are accepted. Site IDs are compared case-sensitively after trimming surrounding whitespace. Each record must have the same number of fields as the header.

| Exit code | Meaning |
| --- | --- |
| `0` | Inventory passed |
| `1` | Inventory failed validation |
| `2` | Invalid command usage, unreadable inventory, or invalid approval file |
| `3` | Drift with `--fail-on-change`, or unexpected or missing approved changes |

Pass the path to your own export to run the same checks locally.

```sh
python3 validate_inventory.py path/to/inventory.csv
```

## Use in automation

Run the comparison before handing an inventory to operations. A successful
run writes the changes to standard output and exits with code `0`, even when
it finds additions, removals, or owner changes. Validation and file-reading
errors go to standard error. When row validation fails, the diagnostic
identifies which snapshot needs attention.

[examples/handover-check.sh](examples/handover-check.sh) wraps the
comparison for CI. It takes the proposed snapshot, the baseline, and a report
path, and defaults to the fictional snapshots in `examples/`.

```sh
sh examples/handover-check.sh
```

This prints the three changes and exits with code `0`. Pass an invalid
snapshot to see a failure:

```sh
sh examples/handover-check.sh examples/invalid.csv examples/valid.csv
echo "exit code: $?"
```

The validator reports the two invalid rows in the proposed inventory and
exits with code `1`. The script exits with the same code, so a CI job fails
at this step. Use the exit-code table above to tell the failures apart.

To run the check in GitHub Actions, add this step after checking out the
repository:

```yaml
- name: Compare handover inventories
  run: sh examples/handover-check.sh inventory/proposed.csv inventory/baseline.csv
```

Replace the two paths with your own snapshots.

## Run the tests

```sh
python3 -m unittest discover -s tests -v
```

The [Tests workflow](.github/workflows/tests.yml) runs the suite on Python 3.9 and 3.14 for pushes and pull requests.

The Python 3.14 job measures branch coverage for the validator, including CLI subprocesses. Find the detailed report in each workflow run’s summary or download its `coverage` artifact. The coverage badge shows the most recent successful report from `main`.

## Contributing

See the [contributor guide](CONTRIBUTING.md) for local tests, coverage, and the checks required before merging into `main`.
