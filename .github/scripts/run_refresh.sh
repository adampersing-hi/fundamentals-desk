#!/bin/bash
# Run by the monthly GitHub Actions job (.github/workflows/refresh.yml); can also be run by hand from the project folder.
#
#   bash .github/scripts/run_refresh.sh full      download from the SEC, rebuild, check, publish if clean
#   bash .github/scripts/run_refresh.sh recheck   rebuild and re-check the last download without downloading again
#                                                 (after reviewing a held report and editing pipeline/qa/checked.txt)
#
# Layout: pipeline/ = the code, its lists and the last published extract output (out/, the comparison base for the next
# run); site/ = the live site exactly as published; build/ = scratch copy the checks run against; reports/ = one report
# per run. A clean run replaces site/ and pipeline/out/; a held run leaves both as they were.
# Writes "published=yes|no" to $GITHUB_OUTPUT when run inside GitHub Actions.
set -e -o pipefail
MODE="${1:-full}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT/pipeline"

# the comparison base: what was last published (the refresh also does this itself before a full download)
rm -rf out_prev && cp -r out out_prev
# scratch copy of the page for the checks; refresh.sh fills its data/ and tools/
rm -rf "$ROOT/build" && mkdir -p "$ROOT/build" && cp "$ROOT/site/index.html" "$ROOT/build/"
[ -f "$ROOT/site/CNAME" ] && cp "$ROOT/site/CNAME" "$ROOT/build/"  # keep the custom domain record with the site

export TOOLKIT_DIR="$ROOT/build" LIVE_DIR="$ROOT/site"
export RECHECK_HINT="re-check it: on GitHub, Actions -> Monthly refresh -> Run workflow -> mode recheck (by hand: bash .github/scripts/run_refresh.sh recheck)"
if [ "$MODE" = "recheck" ]; then
  if [ ! -f raw/tickers.json ]; then echo "recheck needs the last download (pipeline/raw); none found"; exit 2; fi
  export SKIP_FETCH=1
fi
if ! bash refresh.sh 2>&1 | tee refresh.log; then
  # the refresh itself crashed (a download or code error): hold, and say so in the report
  mkdir -p out
  { echo "# Refresh report $(date +%F)"; echo; echo "**The refresh stopped with an error, so nothing was published.**"
    echo "**Publishing:** HELD: the live site still shows the last good version."; echo; echo "## End of the log"; echo
    echo '```'; tail -40 refresh.log; echo '```'
    for f in supp_last.log ext_last.log; do [ -s "$f" ] && { echo; echo "## End of $f"; echo; echo '```'; tail -25 "$f"; echo '```'; }; done
  } > out/refresh_report.md
fi

# keep a copy of every run's report
STAMP="$(TZ=America/New_York date +%Y-%m-%d_%H%M)"
cp out/refresh_report.md "$ROOT/reports/${STAMP}_${MODE}.md"
cp out/refresh_report.md "$ROOT/reports/latest.md"

if grep -q "^Published to" refresh.log; then
  PUBLISHED=yes
else
  PUBLISHED=no
  # a held run doesn't change the published comparison base
  git -C "$ROOT" checkout -- pipeline/out 2>/dev/null || true
  git -C "$ROOT" clean -fdq pipeline/out 2>/dev/null || true
fi
[ -n "$GITHUB_OUTPUT" ] && echo "published=$PUBLISHED" >> "$GITHUB_OUTPUT"
echo "published=$PUBLISHED"
