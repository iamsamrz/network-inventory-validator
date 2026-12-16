"""Validate a CSV inventory before handing it over to operations."""

import argparse
import csv
import json
import sys
from pathlib import Path


CHANGE_FIELDS = {
    "added": {"site_id", "owner"},
    "removed": {"site_id", "previous_owner"},
    "owner_changed": {"site_id", "previous_owner", "owner"},
}


def _read_inventory(path: Path) -> tuple[dict[str, str], list[str], dict[str, int]]:
    owners = {}
    issues = []
    first_seen = {}
    row_starts = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        headers = next(reader, [])
        if len(headers) != len(set(headers)):
            return owners, ["CSV contains duplicate column names."], row_starts
        missing = {"site_id", "owner"} - set(headers)
        if missing:
            return owners, [f"Missing required columns: {', '.join(sorted(missing))}."], row_starts
        found_record = False
        previous_end = reader.line_num
        site_column = headers.index("site_id")
        owner_column = headers.index("owner")
        for row in reader:
            start = previous_end + 1
            line = previous_end = reader.line_num
            if not row:
                continue
            found_record = True
            if len(row) != len(headers):
                issues.append(f"Line {line}: field count does not match the header.")
                continue
            site_id = row[site_column].strip()
            if not site_id:
                issues.append(f"Line {line}: missing site ID.")
            elif site_id in first_seen:
                issues.append(
                    f"Line {line}: duplicate site ID {site_id!r} "
                    f"(first seen on line {first_seen[site_id]})."
                )
            else:
                first_seen[site_id] = line
                row_starts[site_id] = start

            owner = row[owner_column].strip()
            if site_id:
                owners[site_id] = owner
            if not owner:
                issues.append(f"Line {line}: missing owner.")

    if not found_record:
        issues.append("Inventory has no records.")
    return owners, issues, row_starts


def read_inventory(path: Path) -> tuple[dict[str, str], list[str]]:
    owners, issues, _ = _read_inventory(path)
    return owners, issues


def validate(path: Path) -> list[str]:
    return read_inventory(path)[1]


def compare_inventories(baseline: dict[str, str], proposed: dict[str, str]) -> dict:
    return {
        "added": [
            {"site_id": site, "owner": proposed[site]}
            for site in sorted(proposed.keys() - baseline.keys())
        ],
        "removed": [
            {"site_id": site, "previous_owner": baseline[site]}
            for site in sorted(baseline.keys() - proposed.keys())
        ],
        "owner_changed": [
            {"site_id": site, "previous_owner": baseline[site], "owner": proposed[site]}
            for site in sorted(proposed.keys() & baseline.keys())
            if baseline[site] != proposed[site]
        ],
    }


def format_changes(changes: dict) -> list[str]:
    return [
        *(f"Added {change['site_id']!r} (owner: {change['owner']!r})"
          for change in changes["added"]),
        *(f"Removed {change['site_id']!r} (previous owner: {change['previous_owner']!r})"
          for change in changes["removed"]),
        *(f"Owner changed for {change['site_id']!r}: "
          f"{change['previous_owner']!r} -> {change['owner']!r}"
          for change in changes["owner_changed"]),
    ]


def describe_changes(baseline: dict[str, str], proposed: dict[str, str]) -> list[str]:
    return format_changes(compare_inventories(baseline, proposed))


def unique_json_object(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def read_policy_json(path: Path):
    with path.open(encoding="utf-8-sig") as source:
        try:
            return json.load(source, object_pairs_hook=unique_json_object)
        except RecursionError:
            raise ValueError("policy JSON is nested too deeply") from None


def read_expected_changes(path: Path) -> dict:
    approved = read_policy_json(path)
    if not isinstance(approved, dict) or approved.keys() != CHANGE_FIELDS.keys():
        raise ValueError("expected an object with added, removed, and owner_changed arrays")

    seen = set()
    for kind, fields in CHANGE_FIELDS.items():
        entries = approved[kind]
        if not isinstance(entries, list):
            raise ValueError(f"{kind} must be an array")
        for index, entry in enumerate(entries, start=1):
            location = f"{kind} entry {index}"
            if not isinstance(entry, dict) or entry.keys() != fields:
                raise ValueError(f"{location} must have these fields: {', '.join(sorted(fields))}")
            if any(not isinstance(value, str) or not value.strip() for value in entry.values()):
                raise ValueError(f"{location} fields must be nonempty strings")
            for field in entry:
                entry[field] = entry[field].strip()
                entry[field].encode("utf-8")
            site = entry["site_id"]
            if site in seen:
                raise ValueError(f"site ID {site!r} has multiple approved changes")
            seen.add(site)
            if kind == "owner_changed" and entry["owner"] == entry["previous_owner"]:
                raise ValueError(f"{location} must specify different owners")
    return approved


def check_expected_changes(changes: dict, approved: dict) -> dict:
    result = {label: {} for label in ("expected", "unexpected", "missing")}
    for kind in CHANGE_FIELDS:
        approved_by_site = {entry["site_id"]: entry for entry in approved[kind]}
        actual_by_site = {entry["site_id"]: entry for entry in changes[kind]}
        result["expected"][kind] = [
            entry for site, entry in actual_by_site.items() if approved_by_site.get(site) == entry
        ]
        result["unexpected"][kind] = [
            entry for site, entry in actual_by_site.items() if approved_by_site.get(site) != entry
        ]
        result["missing"][kind] = [
            entry for site, entry in sorted(approved_by_site.items()) if actual_by_site.get(site) != entry
        ]
    return result


def read_approval_scope(path: Path) -> dict[str, set[str]]:
    scope = read_policy_json(path)
    if not isinstance(scope, dict):
        raise ValueError("expected an object mapping site IDs to arrays of allowed change types")
    for site, kinds in scope.items():
        site.encode("utf-8")
        if not site or site != site.strip():
            raise ValueError("site IDs must be nonempty and have no surrounding whitespace")
        if not isinstance(kinds, list) or any(
            not isinstance(kind, str) or kind not in CHANGE_FIELDS for kind in kinds
        ):
            raise ValueError(f"site {site!r} must list only added, removed, or owner_changed")
        if len(set(kinds)) != len(kinds):
            raise ValueError(f"site {site!r} lists a change type more than once")
    return {site: set(kinds) for site, kinds in scope.items()}


def check_approval_scope(changes: dict, scope: dict[str, set[str]]) -> list[dict]:
    violations = []
    for kind, entries in changes.items():
        for entry in entries:
            site = entry["site_id"]
            allowed = scope.get(site)
            if allowed is None:
                reason = "site_not_allowed"
            elif kind not in allowed:
                reason = "change_type_not_allowed"
            else:
                continue
            violations.append({"site_id": site, "change_type": kind, "reason": reason})
    return violations


def report_error(message: str, output_format: str) -> int:
    if output_format == "json":
        print(json.dumps({"status": "error", "issues": [message]}))
    else:
        print(message, file=sys.stderr)
    return 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path, help="Path to a UTF-8 CSV file")
    parser.add_argument("--baseline", type=Path, help="Compare with a previous CSV inventory")
    comparison_mode = parser.add_mutually_exclusive_group()
    comparison_mode.add_argument(
        "--fail-on-change", action="store_true",
        help="Exit with status 3 if the baseline comparison finds changes",
    )
    comparison_mode.add_argument(
        "--expected-changes", type=Path, metavar="FILE",
        help="Exit with status 3 if the comparison differs from this approval JSON",
    )
    comparison_mode.add_argument(
        "--draft-expected-changes", action="store_true",
        help="Write a draft approval JSON file to standard output",
    )
    parser.add_argument(
        "--approval-scope", type=Path, metavar="FILE",
        help="Restrict changes to the site IDs and change types in this policy JSON",
    )
    parser.add_argument(
        "--format", choices=("text", "json"), default="text",
        help="Choose human-readable text or a machine-readable JSON report",
    )
    args = parser.parse_args()
    if args.approval_scope is not None and args.expected_changes is None:
        parser.error("--approval-scope requires --expected-changes")
    if args.baseline is None:
        if args.fail_on_change:
            parser.error("--fail-on-change requires --baseline")
        if args.expected_changes is not None:
            parser.error("--expected-changes requires --baseline")
        if args.draft_expected_changes:
            parser.error("--draft-expected-changes requires --baseline")

    diagnostic_format = "text" if args.draft_expected_changes else args.format

    try:
        if args.baseline is None:
            issues = validate(args.inventory)
        else:
            proposed, issues, proposed_rows = _read_inventory(args.inventory)
            baseline, baseline_issues = read_inventory(args.baseline)
            issues = [
                *(f"Proposed inventory: {issue}" for issue in issues),
                *(f"Baseline inventory: {issue}" for issue in baseline_issues),
            ]
    except (OSError, UnicodeError, csv.Error) as error:
        return report_error(f"Could not read inventory: {error}", diagnostic_format)

    if issues:
        if diagnostic_format == "json":
            print(json.dumps({"status": "invalid", "issues": issues}))
        else:
            print("\n".join(issues), file=sys.stderr)
        return 1
    if args.baseline is None:
        if args.format == "json":
            print(json.dumps({"status": "valid", "issues": []}))
        else:
            print("Inventory passed validation.")
        return 0

    if args.draft_expected_changes:
        print(json.dumps(compare_inventories(baseline, proposed), indent=2))
        return 0

    if args.expected_changes is not None:
        try:
            approved = read_expected_changes(args.expected_changes)
        except (OSError, ValueError) as error:
            return report_error(f"Invalid expected-changes file: {error}", args.format)
        changes = compare_inventories(baseline, proposed)
        approval = check_expected_changes(changes, approved)
        violations = []
        if args.approval_scope is not None:
            try:
                scope = read_approval_scope(args.approval_scope)
            except (OSError, ValueError) as error:
                return report_error(f"Invalid approval-scope file: {error}", args.format)
            violations = check_approval_scope(changes, scope)
        if args.format == "json":
            affected_sites = {
                entry["site_id"]
                for category in ("unexpected", "missing")
                for entries in approval[category].values()
                for entry in entries
            }
            affected_sites.update(entry["site_id"] for entry in violations)
            report = {
                "status": "changed" if any(changes.values()) else "unchanged",
                "issues": [],
                "changes": changes,
                "approval": approval,
                "proposed_csv": {
                    "path": str(args.inventory),
                    "rows": {site: proposed_rows.get(site) for site in sorted(affected_sites)},
                },
            }
            if args.approval_scope is not None:
                report["approval_scope"] = {"violations": violations}
            print(json.dumps(report))
        else:
            for label, group in approval.items():
                print(f"{label.capitalize()} changes")
                print("\n".join(format_changes(group)) or "(none)")
            for entry in violations:
                reason = entry["reason"].replace("_", " ")
                print(f"Outside approval scope: {entry['site_id']} ({entry['change_type']}, {reason})")
        failed = violations or any(approval["unexpected"].values()) or any(approval["missing"].values())
        return 3 if failed else 0

    if args.format == "json":
        changes = compare_inventories(baseline, proposed)
        has_changes = any(changes.values())
        print(json.dumps({
            "status": "changed" if has_changes else "unchanged",
            "issues": [],
            "changes": changes,
        }))
    else:
        descriptions = describe_changes(baseline, proposed)
        has_changes = bool(descriptions)
        print("\n".join(descriptions) or "No site or owner changes.")
    return 3 if has_changes and args.fail_on_change else 0


if __name__ == "__main__":
    sys.exit(main())
