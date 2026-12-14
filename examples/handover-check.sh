#!/bin/sh
# Compare two inventory snapshots and exit with the validator's status.
# Usage: sh examples/handover-check.sh [PROPOSED] [BASELINE] [REPORT]
root=$(dirname "$0")/..
proposed=${1:-"$root/examples/proposed.csv"}
baseline=${2:-"$root/examples/valid.csv"}
report=${3:-handover-report.txt}

if python3 "$root/validate_inventory.py" "$proposed" --baseline "$baseline" > "$report"; then
    cat "$report"
else
    status=$?
    echo "Handover comparison failed with exit code $status." >&2
    exit "$status"
fi
