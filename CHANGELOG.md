# Changelog

## Unreleased

<!-- Add user-facing changes here. -->

- Added `--format json` for validation diagnostics and structured comparison results without changing CLI exit codes.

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
