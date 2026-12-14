"""Validate a CSV inventory before handing it over to operations."""

import argparse
import csv
import sys
from pathlib import Path


def read_inventory(path: Path) -> tuple[dict[str, str], list[str]]:
    owners = {}
    issues = []
    first_seen = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)):
            return owners, ["CSV contains duplicate column names."]
        missing = {"site_id", "owner"} - set(headers)
        if missing:
            return owners, [f"Missing required columns: {', '.join(sorted(missing))}."]
        found_record = False
        for row in reader:
            found_record = True
            line = reader.line_num
            if None in row or any(value is None for value in row.values()):
                issues.append(f"Line {line}: field count does not match the header.")
                continue
            site_id = row["site_id"].strip()
            if not site_id:
                issues.append(f"Line {line}: missing site ID.")
            elif site_id in first_seen:
                issues.append(
                    f"Line {line}: duplicate site ID {site_id!r} "
                    f"(first seen on line {first_seen[site_id]})."
                )
            else:
                first_seen[site_id] = line

            owner = row["owner"].strip()
            if site_id:
                owners[site_id] = owner
            if not owner:
                issues.append(f"Line {line}: missing owner.")

    if not found_record:
        issues.append("Inventory has no records.")
    return owners, issues


def validate(path: Path) -> list[str]:
    return read_inventory(path)[1]


def describe_changes(baseline: dict[str, str], proposed: dict[str, str]) -> list[str]:
    changes = []
    for site in sorted(proposed.keys() - baseline.keys()):
        changes.append(f"Added {site!r} (owner: {proposed[site]!r})")
    for site in sorted(baseline.keys() - proposed.keys()):
        changes.append(f"Removed {site!r} (previous owner: {baseline[site]!r})")
    for site in sorted(baseline.keys() & proposed.keys()):
        if baseline[site] != proposed[site]:
            changes.append(f"Owner changed for {site!r}: {baseline[site]!r} -> {proposed[site]!r}")
    return changes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path, help="Path to a UTF-8 CSV file")
    parser.add_argument("--baseline", type=Path, help="Compare with a previous CSV inventory")
    parser.add_argument(
        "--fail-on-change", action="store_true",
        help="Exit with status 3 if the baseline comparison finds changes",
    )
    args = parser.parse_args()
    if args.fail_on_change and args.baseline is None:
        parser.error("--fail-on-change requires --baseline")

    try:
        if args.baseline is None:
            issues = validate(args.inventory)
        else:
            proposed, issues = read_inventory(args.inventory)
            baseline, baseline_issues = read_inventory(args.baseline)
            issues = [
                *(f"Proposed inventory: {issue}" for issue in issues),
                *(f"Baseline inventory: {issue}" for issue in baseline_issues),
            ]
    except (OSError, UnicodeError, csv.Error) as error:
        print(f"Could not read inventory: {error}", file=sys.stderr)
        return 2

    if issues:
        print("\n".join(issues), file=sys.stderr)
        return 1
    if args.baseline is None:
        print("Inventory passed validation.")
    else:
        changes = describe_changes(baseline, proposed)
        print("\n".join(changes) if changes else "No site or owner changes.")
        if changes and args.fail_on_change:
            return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
