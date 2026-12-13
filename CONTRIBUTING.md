# Contributing

Run the commands below from the repository root. The validator and tests use the Python standard library and support Python 3.9 or later.

## Run the tests

```sh
python3 -m unittest discover -s tests -v
```

The suite exercises the command-line interface with fictional CSV inventories. Use fictional site IDs and owners in any new fixtures.

## Measure coverage locally

Use Python 3.14 to match the coverage job. Create an isolated environment and install the same coverage.py version as CI.

```sh
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install "coverage==7.15.4"
python -m coverage erase
python -m coverage run -m unittest discover -s tests -v
python -m coverage combine
python -m coverage report -m
python -m coverage json -o coverage.json
```

The activation command above is for bash and zsh. In PowerShell, activate with `.venv\Scripts\Activate.ps1`.

The [coverage configuration](.coveragerc) measures statements and branches in the validator, including subprocesses launched by the CLI tests. The terminal report lists missed lines and branches. To apply the same cutoff as CI, check the unrounded percentage in the JSON report.

```sh
python -c "import json, sys; sys.exit(0 if json.load(open('coverage.json', encoding='utf-8'))['totals']['percent_covered'] >= 95 else 1)"
```

## Merge requirements

Open a pull request targeting `main`. Both jobs in the [Tests workflow](.github/workflows/tests.yml) must pass before the PR can merge.

| Required check | What must pass |
| --- | --- |
| `test (3.9, ubuntu-22.04)` | The full CLI test suite on Python 3.9. |
| `test (3.14, ubuntu-24.04)` | The full CLI test suite on Python 3.14 and at least 95% combined statement and branch coverage. |

If coverage fails, open the Python 3.14 job summary or download the `coverage` artifact from the workflow run to find what the tests missed.
