"""Validate proposed handover policies and summarize their changes from the PR base."""

import argparse
import json
import os
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validate_inventory import read_approval_scope, read_expected_changes


def approval_rows(policy):
    return {
        (entry["site_id"], kind, entry.get("previous_owner", ""), entry.get("owner", ""))
        for kind, entries in policy.items()
        for entry in entries
    }


def scope_rows(policy):
    return {(site, kind) for site, kinds in policy.items() for kind in kinds}


def markdown_cell(value):
    special = str.maketrans({char: f"&#{ord(char)};" for char in "|[]*_~`\\#"})
    return escape(" ".join(value.splitlines())).translate(special)


def summarize_changes(summary, columns, previous, proposed):
    added = proposed - previous
    removed = previous - proposed
    if not (added or removed):
        summary.append("No changes.")
        return
    summary.extend([
        "| " + " | ".join(("Change", *columns)) + " |",
        "| " + " | ".join(["---"] * (len(columns) + 1)) + " |",
    ])
    for change, rows in (("Added", added), ("Removed", removed)):
        for row in sorted(rows):
            cells = [change, *(markdown_cell(value) or "—" for value in row)]
            summary.append("| " + " | ".join(cells) + " |")


def preview_invalid_file(report, path, error):
    if "suggested_fixes" not in report:
        return
    diagnostic = {"path": str(path), "message": str(error)}
    if isinstance(error, json.JSONDecodeError):
        diagnostic.update(line=error.lineno, column=error.colno)
    report["suggested_fixes"].append({
        "reason": "invalid_policy",
        "options": [{"action": "repair_policy_file", **diagnostic}],
    })


def preview_policy_edits(report, args, approvals, missing, extra):
    fixes = report["suggested_fixes"]
    scope_file = str(args.proposed_scope)
    approvals_file = str(args.proposed_approvals)
    approvals_by_permission = {
        (entry["site_id"], kind): entry
        for kind, entries in approvals.items()
        for entry in entries
    }
    for site, kind in missing:
        fixes.append({
            "reason": "missing_scope",
            "site_id": site,
            "change_type": kind,
            "options": [
                {"action": "add_scope_permission", "path": scope_file},
                {
                    "action": "remove_exact_approval", "path": approvals_file,
                    "approval": approvals_by_permission[site, kind],
                },
            ],
        })
    for site, kind in extra:
        fixes.append({
            "reason": "extra_permission",
            "site_id": site,
            "change_type": kind,
            "options": [{"action": "remove_scope_permission", "path": scope_file}],
        })


def summarize_preview(fixes):
    lines = ["", "### Suggested policy edits", ""]
    if not fixes:
        return [*lines, "No policy edits suggested."]
    for fix in fixes:
        if fix["reason"] == "invalid_policy":
            diagnostic = fix["options"][0]
            path = markdown_cell(diagnostic["path"])
            message = markdown_cell(diagnostic["message"])
            lines.append(f"- Correct {path} and rerun the check. {message}")
            continue
        site = markdown_cell(fix["site_id"])
        kind = markdown_cell(fix["change_type"])
        scope = markdown_cell(fix["options"][0]["path"])
        if fix["reason"] == "extra_permission":
            lines.append(f"- Remove only the {kind} permission for {site} in {scope}.")
        else:
            approvals = markdown_cell(fix["options"][1]["path"])
            lines.append(
                f"- For {site}, add {kind} in {scope} if intended, "
                f"or remove the exact {kind} approval in {approvals}."
            )
    return lines


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-approvals", type=Path)
    parser.add_argument("--base-scope", type=Path)
    parser.add_argument("--proposed-approvals", type=Path, required=True)
    parser.add_argument("--proposed-scope", type=Path, required=True)
    parser.add_argument("--mode", default="warn", help="warn or strict")
    parser.add_argument("--report", type=Path, help="Write the JSON policy report to this path")
    parser.add_argument(
        "--preview-fixes", action="store_true",
        help="Suggest policy edits in the summary and optional report without applying them",
    )
    args = parser.parse_args()
    if args.preview_fixes and args.report is not None:
        inputs = (args.base_approvals, args.base_scope, args.proposed_approvals, args.proposed_scope)
        try:
            report_path = args.report.resolve()
            for path in inputs:
                if path is not None and (
                    report_path == path.resolve()
                    or (report_path.exists() and path.exists() and report_path.samefile(path))
                ):
                    print("The preview report must use a separate path from all policy inputs.", file=sys.stderr)
                    return 2
        except (OSError, RuntimeError) as error:
            print(f"Could not validate the preview report path: {error}", file=sys.stderr)
            return 2
    strict_scope = args.mode == "strict"
    report = {"mode": args.mode, "changes": {}, "issues": []}
    if args.mode not in ("warn", "strict"):
        issue = f"Invalid policy check mode {args.mode!r}; expected warn or strict."
        report["issues"].append(issue)
        print(issue, file=sys.stderr)
        summary = ["## Invalid policy check configuration", "", markdown_cell(issue)]
        return write_results(args.report, report, summary, 2)
    if args.preview_fixes:
        report["suggested_fixes"] = []
    mode = "Strict" if strict_scope else "Warn"
    summary = ["## Handover policy changes", "", f"Scope mode: **{mode}**", ""]
    policies = (
        ("approvals", args.base_approvals, args.proposed_approvals, read_expected_changes,
         "Exact approvals", approval_rows, ("site_id", "change_type", "previous_owner", "owner"),
         ("Site ID", "Change type", "Previous owner", "Proposed owner")),
        ("scope", args.base_scope, args.proposed_scope, read_approval_scope,
         "Scope permissions", scope_rows, ("site_id", "change_type"), ("Site ID", "Change type")),
    )
    proposed_policies = {}
    base_policies = {}
    for key, base_path, path, validate, title, rows, fields, columns in policies:
        if not path.is_file() or path.is_symlink() or path.parent.is_symlink():
            report["issues"].append(f"{path}: expected a regular policy file")
            preview_invalid_file(report, path, ValueError("expected a regular policy file"))
            continue
        try:
            proposed = validate(path)
        except (OSError, ValueError) as error:
            report["issues"].append(f"{path}: {error}")
            preview_invalid_file(report, path, error)
            continue
        print(f"{path}: valid")
        proposed_policies[key] = proposed

        summary.extend([f"### {title}", ""])
        try:
            previous = validate(base_path) if base_path is not None else {}
        except (OSError, ValueError) as error:
            summary.append("The base policy is invalid, so a change summary is unavailable.")
            report["changes"][key] = None
            report.setdefault("base_issues", {})[key] = str(error)
            preview_invalid_file(report, base_path, error)
        else:
            base_policies[key] = previous
            before, after = rows(previous), rows(proposed)
            summarize_changes(summary, columns, before, after)
            report["changes"][key] = {
                "added": [dict(zip(fields, row)) for row in sorted(after - before)],
                "removed": [dict(zip(fields, row)) for row in sorted(before - after)],
            }
        summary.append("")

    if report["issues"]:
        summary.extend(["### Invalid policy", "", *(
            "- " + markdown_cell(issue) for issue in report["issues"]
        )])
        return write_results(args.report, report, summary, 2)

    approvals = approval_rows(proposed_policies["approvals"])
    scope = scope_rows(proposed_policies["scope"])
    approved_permissions = {(site, kind) for site, kind, _, _ in approvals}
    mismatches = sorted(approved_permissions - scope)
    summary.extend(["### Policy consistency", ""])
    if mismatches:
        summary.extend([
            "These exact approvals need a corresponding scope permission.",
            "",
            "| Site ID | Change type missing from scope |",
            "| --- | --- |",
        ])
        for site, kind in mismatches:
            summary.append(f"| {markdown_cell(site)} | {markdown_cell(kind)} |")
    else:
        summary.append("Every exact approval is covered by the scope.")

    extra_permissions = []
    if "scope" in base_policies or strict_scope:
        base_scope = scope_rows(base_policies.get("scope", {}))
        extra_permissions = sorted(scope - base_scope - approved_permissions)
        if extra_permissions:
            if not strict_scope:
                message = "New scope permissions have no matching exact approval. See the policy summary."
                if os.environ.get("GITHUB_STEP_SUMMARY"):
                    print(f"::warning title=Handover least privilege::{message}")
                else:
                    print(f"Warning: {message}", file=sys.stderr)
            heading = "Least-privilege violation" if strict_scope else "Least-privilege warning"
            summary.extend([
                "",
                f"### {heading}",
                "",
                "These newly allowed change types have no matching exact approval.",
                "",
                "| Site ID | Newly allowed change type |",
                "| --- | --- |",
            ])
            for site, kind in extra_permissions:
                summary.append(f"| {markdown_cell(site)} | {markdown_cell(kind)} |")
    else:
        summary.extend(["", "Least-privilege comparison skipped because the base scope is invalid."])
        report["least_privilege_evaluated"] = False

    report["missing_permissions"] = [
        {"site_id": site, "change_type": kind} for site, kind in mismatches
    ]
    report["extra_permissions"] = [
        {"site_id": site, "change_type": kind} for site, kind in extra_permissions
    ]
    if args.preview_fixes:
        preview_policy_edits(report, args, proposed_policies["approvals"], mismatches, extra_permissions)
    if mismatches:
        print("Policy consistency check failed: exact approvals are missing scope permissions.", file=sys.stderr)
    if strict_scope and extra_permissions:
        print("Strict scope check failed: new scope permissions are missing exact approvals.", file=sys.stderr)
    return write_results(args.report, report, summary, 3 if mismatches or (strict_scope and extra_permissions) else 0)


def write_results(path, report, summary, code):
    report["status"] = {0: "passed", 2: "invalid", 3: "failed"}[code]
    if "suggested_fixes" in report:
        summary.extend(summarize_preview(report["suggested_fixes"]))
    summary_text = "\n".join(summary) + "\n"
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    try:
        if path is not None:
            path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        if summary_path:
            with Path(summary_path).open("a", encoding="utf-8") as destination:
                destination.write(summary_text)
        else:
            print(summary_text, end="")
    except OSError as error:
        print(f"Could not write policy check output: {error}", file=sys.stderr)
        return 2
    return code


if __name__ == "__main__":
    sys.exit(main())
