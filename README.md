# Network Inventory Validator

[![Tests](https://github.com/iamsamrz/network-inventory-validator/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/iamsamrz/network-inventory-validator/actions/workflows/tests.yml) [![Latest release](https://img.shields.io/github/v/release/iamsamrz/network-inventory-validator?label=latest%20release)](https://github.com/iamsamrz/network-inventory-validator/releases/latest) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](https://github.com/iamsamrz/network-inventory-validator/blob/main/LICENSE) [![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](https://github.com/iamsamrz/network-inventory-validator#quick-start) [![Branch coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2Fiamsamrz%2Fnetwork-inventory-validator%2Fcoverage-badge%2Fcoverage-badge.json&cacheSeconds=300)](https://github.com/iamsamrz/network-inventory-validator/actions/workflows/tests.yml?query=branch%3Amain)

A Python command-line tool that checks a site inventory before it goes to network operations. It catches duplicate site IDs, missing owners, and malformed rows in CSV exports.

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

## CSV format

Use a UTF-8 CSV with a header row containing `site_id` and `owner`. Optional columns such as `site_name` are accepted. Site IDs are compared case-sensitively after trimming surrounding whitespace. Each record must have the same number of fields as the header.

| Exit code | Meaning |
| --- | --- |
| `0` | Inventory passed |
| `1` | Inventory failed validation |
| `2` | Invalid command usage or the input could not be read as CSV |
| `3` | Valid inventories differ and `--fail-on-change` was supplied |

Pass the path to your own export to run the same checks locally.

```sh
python3 validate_inventory.py path/to/inventory.csv
```

## Run the tests

```sh
python3 -m unittest discover -s tests -v
```

The [Tests workflow](.github/workflows/tests.yml) runs the suite on Python 3.9 and 3.14 for pushes and pull requests.

The Python 3.14 job measures branch coverage for the validator, including CLI subprocesses. Find the detailed report in each workflow run’s summary or download its `coverage` artifact. The coverage badge shows the most recent successful report from `main`.

## Contributing

See the [contributor guide](CONTRIBUTING.md) for local tests, coverage, and the checks required before merging into `main`.
