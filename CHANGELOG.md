# Changelog

## Unreleased

<!-- Add user-facing changes here. -->

- Added `--fail-on-change` so automation can detect inventory differences through the comparison exit status.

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
