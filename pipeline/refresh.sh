#!/bin/bash
# Full refresh: keep the ticker list current, pull SEC data for every company, rebuild the data files and the Companies list,
# pack them into the app, run the QA checks, write a report of anything a person should look at (out/refresh_report.md),
# and publish to the live site only if the report is clean.
#
#   bash refresh.sh                  full refresh (downloads from the SEC)
#   SKIP_FETCH=1 bash refresh.sh     re-check: rebuild and re-run every check on the data already downloaded, without
#                                    downloading again. Use it after adding reviewed flags to qa/checked.txt (or after a
#                                    code fix) to release a held update.
#
# Settings (environment variables, all optional):
#   TOOLKIT_DIR  the page's working folder (index.html, data/, tools/); default ../toolkit next to this folder
#   LIVE_DIR     the folder the web server serves. If set, a clean refresh is copied there; a refresh whose report
#                needs a look is held and the live site keeps the last good version. If not set, nothing is published.
#   QA_PORT      local port for the browser checks; default 8765
set -e
SEC_DIR="$(cd "$(dirname "$0")" && pwd)"
TOOLKIT_DIR="${TOOLKIT_DIR:-$SEC_DIR/../toolkit}"
PORT="${QA_PORT:-8765}"
cd "$SEC_DIR"
if [ -z "$SKIP_FETCH" ]; then
  python3 sp/update_tickers.py   # S&P 500 joiners, ticker renames, re-registration warnings -> tickers.txt, out/changes.json
  python3 fetch.py $(cat tickers.txt)
  # backup source: filings the SEC's combined feed is missing, read from each filing's own XBRL data file
  python3 supplement.py $(cat tickers.txt) > supp_last.log 2>&1
  rm -rf out_prev && cp -r out out_prev   # keep the previous run for the report's comparison
fi
python3 extract.py $(cat tickers.txt) > ext_last.log 2>&1
python3 sp/build_companies.py
# pack company files into shards of 10 (the page host allows at most 512 files) plus index.json and companies.json
python3 shard.py "$TOOLKIT_DIR/data"
# keep the tool's own backup copies of the scripts and lists in step with the ones that just ran
mkdir -p "$TOOLKIT_DIR/tools"
for f in extract.py fetch.py supplement.py shard.py report.py refresh.sh; do cp "$f" "$TOOLKIT_DIR/tools/$f.txt"; done
for f in update_tickers.py build_companies.py gics.py; do cp "sp/$f" "$TOOLKIT_DIR/tools/$f.txt"; done
for f in gics_fallback.json ciks.json names.json; do [ -f "sp/$f" ] && cp "sp/$f" "$TOOLKIT_DIR/tools/$f.txt"; done
for f in qa/*.py qa/checked.txt; do cp "$f" "$TOOLKIT_DIR/tools/$(basename "$f").txt"; done
cp tickers.txt "$TOOLKIT_DIR/tools/tickers.txt"

rm -f qa_*.log   # never let an old log stand in for a check that didn't run
# data checks (no browser): figures traced back to the SEC files, accounting rules, jumps, own-total cash;
# core metrics recomputed; every metric compared with all other companies
python3 qa/crosscheck.py 600 > qa_crosscheck.log 2>&1 || true
python3 qa/recompute.py > qa_recompute.log 2>&1 || true
python3 qa/outliers.py > qa_outliers.log 2>&1 || true
# 10-K check: every company new since the last published version, plus 10 at random, against the statements in its
# latest 10-K (downloads those pages from the SEC)
PREV_INDEX="$SEC_DIR/out_prev/index.json"
[ -n "$LIVE_DIR" ] && [ -f "$LIVE_DIR/data/index.json" ] && PREV_INDEX="$LIVE_DIR/data/index.json"
NEW=$(python3 -c "
import json,sys
old={r['ticker'] for r in json.load(open('$PREV_INDEX'))} if __import__('os').path.exists('$PREV_INDEX') else set()
print(','.join(sorted(r['ticker'] for r in json.load(open('out/index.json')) if r['ticker'] not in old)))")
TICKERS="$NEW" python3 qa/tenk_check.py 10 "$(date +%F)" > qa_tenk.log 2>&1 || true
# browser checks against the local copy of the page
cd "$TOOLKIT_DIR"
python3 -m http.server "$PORT" >/dev/null 2>&1 & SRV=$!; sleep 1
export QA_PORT="$PORT"
python3 "$SEC_DIR"/qa/qa_all.py > "$SEC_DIR"/qa_all.log 2>&1 || true
python3 "$SEC_DIR"/qa/metric_audit.py > "$SEC_DIR"/qa_metric_audit.log 2>&1 || true
python3 "$SEC_DIR"/qa/flaglinks.py > "$SEC_DIR"/qa_flaglinks.log 2>&1 || true
python3 "$SEC_DIR"/qa/site_audit.py > "$SEC_DIR"/qa_site_audit.log 2>&1 || true   # every tab and every company as visitors see it
kill $SRV 2>/dev/null || true
cd "$SEC_DIR"
python3 report.py

# publish only a clean refresh
CLEAN=$(python3 -c "import json;print('yes' if not json.load(open('out/refresh_report.json'))['needsLook'] else 'no')")
if [ -z "$LIVE_DIR" ]; then
  STATUS="Not published: no live folder is set (LIVE_DIR). Report clean: $CLEAN."
elif [ "$CLEAN" = "yes" ]; then
  # copy to a fresh folder beside the live one, then swap it in, so visitors never see a half-copied site
  rm -rf "$LIVE_DIR.new" && mkdir -p "$LIVE_DIR.new" && cp -r "$TOOLKIT_DIR/index.html" "$TOOLKIT_DIR/data" "$TOOLKIT_DIR/tools" "$LIVE_DIR.new/"
  rm -rf "$LIVE_DIR.old"; [ -d "$LIVE_DIR" ] && mv "$LIVE_DIR" "$LIVE_DIR.old"; mv "$LIVE_DIR.new" "$LIVE_DIR"; rm -rf "$LIVE_DIR.old"
  STATUS="Published to $LIVE_DIR on $(date '+%F %H:%M')."
else
  STATUS="HELD: the report has items that need a look, so the live site still shows the last good version. Review each item; if it's a real number, add it to qa/checked.txt; if it's an error, fix it; then ${RECHECK_HINT:-run  SKIP_FETCH=1 bash refresh.sh}"
fi
python3 - "$STATUS" <<'PY'
import sys, re
p = "out/refresh_report.md"; s = open(p).read()
s = re.sub(r"\n\*\*Publishing:\*\*.*", "", s)
lines = s.split("\n"); lines.insert(3, f"**Publishing:** {sys.argv[1]}\n")
open(p, "w").write("\n".join(lines))
PY
echo "$STATUS"
echo "refresh done; report: $SEC_DIR/out/refresh_report.md"
