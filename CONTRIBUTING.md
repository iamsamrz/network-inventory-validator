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

## Update the changelog

Add a short bullet under [Unreleased in CHANGELOG.md](CHANGELOG.md#unreleased) when your pull request changes something users will notice. Examples include new CLI options, changes to accepted CSV input, fixes that affect validation results, and changes to exit codes or Python requirements. Describe what changed from the user's perspective. Internal refactoring, test-only changes, and CI maintenance can usually skip an entry.

### Prepare a release

1. In `CHANGELOG.md`, add a versioned heading directly below **Unreleased**. Match the existing format. For example, use `## [v1.2.0](https://github.com/iamsamrz/network-inventory-validator/releases/tag/v1.2.0) · YYYY-MM-DD`, replacing the example version and date with the tag and planned release date.
2. Move the entries included in the release under the new heading. Keep **Unreleased** at the top for future entries and leave any changes excluded from the release there.
3. Open a pull request for the changelog update and merge it into `main` after the required checks pass.
4. Tag the commit on `main` that contains the new section and push the tag. For example, after pulling the merged release commit:

   ```sh
   git tag v1.2.0 <release-commit-sha>
   git push origin refs/tags/v1.2.0
   ```

   Replace the example tag and commit with the version and commit you plan to release. The [Publish release workflow](.github/workflows/release.yml) reads the matching dated section from the tagged commit and publishes its contents as the GitHub release notes. A missing, duplicate, or empty section fails the workflow before a release is created. Existing releases are kept as published.

## Merge requirements

Open a pull request targeting `main`. Both jobs in the [Tests workflow](.github/workflows/tests.yml) must pass before the PR can merge.

| Required check | What must pass |
| --- | --- |
| `test (3.9, ubuntu-22.04)` | The full CLI test suite on Python 3.9. |
| `test (3.14, ubuntu-24.04)` | The full CLI test suite on Python 3.14 and at least 95% combined statement and branch coverage. |

If coverage fails, open the Python 3.14 job summary or download the `coverage` artifact from the workflow run to find what the tests missed.

## Enable auto-merge

1. Open a pull request targeting `main`.
2. In the merge box, choose **Enable auto-merge** while the required checks are pending. You need write access to the repository.
3. Choose a merge method and confirm. GitHub merges the pull request automatically once both required test jobs pass, including the 95% coverage check.

After the merge, GitHub automatically deletes the pull request’s source branch if it’s eligible for deletion under the repository’s branch rules. The merged pull request stays available in GitHub.

[GitHub Docs on auto-merge](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/automatically-merging-a-pull-request)
