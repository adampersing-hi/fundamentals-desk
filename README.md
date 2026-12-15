# Fundamentals Desk

An educational stock-fundamentals dashboard built from SEC filings: about 600 companies (the S&P 500 plus others in
the same industries), five fiscal years plus the trailing twelve months, metric cards, red-flag checks and
industry measures. Live at **https://fd.hudsoninferences.com**.

This is an educational tool and not financial advice.

## How it updates

On the last day of each month a GitHub Actions job (`.github/workflows/refresh.yml`) runs the whole refresh with no
person or AI involved:

1. Updates the company list (S&P 500 joiners, ticker renames) and downloads each company's data from the SEC.
2. Rebuilds every company's figures, metrics and red flags (`pipeline/extract.py`).
3. Runs every check: figures traced back to the SEC files, accounting identities, recomputed metrics, values far
   outside the range of other companies, a comparison with the statements in the latest 10-K for every newly added
   company plus 10 at random, and a browser check of every tab and every company.
4. Writes a report (`reports/`). If it says **Nothing needs a look**, the new version is published. If anything
   needs a look, the site keeps the last good version and the run is marked failed, so GitHub emails the owner.

### When a refresh is held

Open `reports/latest.md`. Each item is either a real number (add it to `pipeline/qa/checked.txt` with the reason, so
it isn't raised again) or an error to fix in the code. Then go to **Actions → Monthly refresh → Run workflow** and
choose **recheck**: it re-runs every check on the same download and publishes if clean.

## Layout

| Folder | What's in it |
|---|---|
| `site/` | The live site exactly as published: `index.html`, `data/` (company data in files of 10), `tools/` (copies of the code, linked from the page) |
| `pipeline/` | The refresh code (`refresh.sh` runs it all), the company and industry lists, the checks (`qa/`) and the last published output (`out/`, the comparison base for the next run) |
| `reports/` | One report per run; `latest.md` is the newest |
| `.github/` | The monthly job, the publish job and the script they run |

The SEC downloads (about 3 GB) are not stored in the project; the monthly job keeps them in its cache between runs.

## Settings

- **Variable `SEC_USER_AGENT`** (Settings → Secrets and variables → Actions → Variables): the name and contact address
  the SEC asks automated tools to send, e.g. `Fundamentals Desk sec@hudsoninferences.com`.
- **Pages** (Settings → Pages): source "GitHub Actions"; custom domain `fd.hudsoninferences.com`; Enforce HTTPS.

## Running it by hand

Needs Python 3.12+, `pip install playwright beautifulsoup4` and `python -m playwright install --with-deps chromium`.

```
SEC_USER_AGENT="Name contact@domain" bash .github/scripts/run_refresh.sh full      # full refresh
SEC_USER_AGENT="Name contact@domain" bash .github/scripts/run_refresh.sh recheck   # re-check the last download
```

## Sources

SEC EDGAR APIs (company facts and submissions) and each filing's own XBRL data; the S&P 500 list from Wikipedia.
The References tab on the site lists the works behind the metrics and thresholds.
