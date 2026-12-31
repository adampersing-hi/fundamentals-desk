# Refresh report 2026-12-31

**4 item(s) need a look.**
**Publishing:** HELD: the report has items that need a look, so the live site still shows the last good version. Review each item; if it's a real number, add it to qa/checked.txt; if it's an error, fix it; then re-check it: on GitHub, Actions -> Monthly refresh -> Run workflow -> mode recheck (by hand: bash .github/scripts/run_refresh.sh recheck)


## Needs a look

**Ticker now belongs to a different SEC registration: the company may have re-registered under a new holding company. Its older years may be missing until the old registration is added to sp/predecessors.json**

- SYY: CIK 0000096021 → 0002134688

**Companies that disappeared from the tool**

- SYY

**QA check outliers reported problems: each item is a real number to add to qa/checked.txt, or an error to fix**

- companies 612; outliers on the checked list 215; extreme only because the divisor is tiny (for information) 170
- problems 3
- MU eps 2026-12-03: 110.9 (other companies mostly -9.3 to 42.5)
- MU rev-growth 2026-12-03: 3.329 (other companies mostly -0.344 to 1.42)
- LNG roe 2023-12-31: 9.451 (other companies mostly -0.716 to 3.39)

**QA check tenk reported problems: each item is a real number to add to qa/checked.txt, or an error to fix**

- skipped, newest 10-K covers a short period: FERG
- problems 1
- RSG 10-K revenue: tool 19,027,000,000 matches no line on the Consolidated Statements of Income (Revenue 16,591,000,000)

## For information

**Kept after leaving the SEC's ticker list (taken private or delisted): figures stop at its last filing**

- AES

**Joined the S&P 500 and added to the tool**

- LNG Cheniere Energy (Oil & Gas Storage & Transportation)

**S&P 500 membership changes (companies stay in the tool either way)**

- ARE: left
- MOS: left
- ROIV: joined

**S&P 500 companies waiting for their first 10-K (listed on the Companies tab)**

- HONA Honeywell Aerospace
- SYY Sysco
- VYLR Vylor

**Figures stop at the last full year because the newest annual report covers less than a year (explained in the Analyzer)**

- FERG: 10-KT for the period ending 2025-12-31
- SKYD: 10-K for the period ending 2025-12-31
- WOLF: 10-K for the period ending 2026-06-28

**Companies with fewer than 3 fiscal years (new listings, spinoffs or re-registrations)**

- SKYD (2 years)

**Summary**

- 612 companies; 15 moved to a newer period; 19 red-flag results changed; 1 new to the tool
