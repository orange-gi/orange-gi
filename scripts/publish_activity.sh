#!/usr/bin/env bash
# Run from a fresh main checkout with an authenticated origin.
set -euo pipefail
case "${1:-}" in
  codex|cursor) provider=$1 ;;
  *) echo "Usage: $0 codex|cursor" >&2; exit 2 ;;
esac

cd "$(git rev-parse --show-toplevel)"
assets=("assets/$provider-activity.json" "assets/$provider-summary.svg"
        "assets/$provider-summary-mobile.svg" "assets/$provider-heatmap.svg"
        "assets/$provider-heatmap-mobile.svg"
        "assets/activity-summary.svg" "assets/activity-summary-mobile.svg")
if [[ "$(git branch --show-current)" != main ]] || ! git diff --quiet HEAD --; then
  echo "Publishing requires a clean checkout of main." >&2
  exit 1
fi
for attempt in 1 2 3; do
  git pull --ff-only origin main
  base=$(git rev-parse HEAD)
  python3 "scripts/update_${provider}_heatmap.py"
  python3 scripts/update_activity_summary.py

  git add -- "${assets[@]}"
  if git diff --cached --quiet; then
    echo "$provider activity is already up to date."
    exit 0
  fi
  git commit -m "Sync $provider profile activity" -- "${assets[@]}"
  if git push origin HEAD:main; then exit 0; fi

  # Another provider can publish during the fetch. Recompute the summary from
  # both new snapshots instead of rebasing a chart calculated from stale data.
  if git fetch origin main && git merge-base --is-ancestor HEAD FETCH_HEAD; then exit 0; fi
  git reset --keep "$base"
done
exit 1
