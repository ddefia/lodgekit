#!/usr/bin/env bash
# Lodge Kit download counts, from GitHub release asset counters.
#   lodge-kit.zip  = zip downloads from the site button (and direct GitHub downloads)
#   SHA256SUMS     = installer runs (install.sh fetches it from GitHub to cross-check)
# Needs: gh (logged in). Usage: bash scripts/downloads.sh
set -euo pipefail
gh api repos/ddefia/lodgekit/releases --paginate --jq '.[] | .tag_name as $t | .assets[] | [$t, .name, .download_count] | @tsv' |
awk -F'\t' '
  { by[$1] = by[$1] sprintf("  %-14s %5d", $2, $3); tot[$2] += $3 }
  END {
    for (t in by) print t by[t] | "sort -rV"; close("sort -rV")
    print ""
    printf "Installer runs (SHA256SUMS): %d\n", tot["SHA256SUMS"]
    printf "Zip downloads (lodge-kit.zip): %d\n", tot["lodge-kit.zip"]
    printf "Total: %d\n", tot["SHA256SUMS"] + tot["lodge-kit.zip"]
  }'
