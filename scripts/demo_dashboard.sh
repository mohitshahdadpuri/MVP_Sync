#!/usr/bin/env bash
# Build the sample dashboard: scan copies of the demo apps, run the AI fixes with the
# fake model (canned replies, no API key, no build), then turn the results into a site.
#   scripts/demo_dashboard.sh [out-dir]      default: site
set -euo pipefail
OUT="${1:-site}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
APPS=(notes-xml notes-rn notes-flutter notes-compose)

mkdir -p "$WORK/apps" "$WORK/reports"
for app in "${APPS[@]}"; do
  cp -r "$ROOT/demo-apps/$app" "$WORK/apps/$app"
done
mvpsync scan "$WORK/apps" --out "$WORK/reports" --quiet
for app in "${APPS[@]}"; do
  mvpsync fix "$WORK/apps/$app" --ai --provider fake \
    --fake-replies "$ROOT/scripts/ai-fake-replies/$app" \
    --no-build --json "$WORK/reports/$app-fixes.json" > /dev/null
done
mvpsync dashboard "$WORK/reports" --out "$OUT"
