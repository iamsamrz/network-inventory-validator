# Changelog

## Unreleased

<!-- Add user-facing changes here. -->

- Added a reusable GitHub Actions composite action that checks reviewed handover changes, summarizes the results, and uploads the JSON report.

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
