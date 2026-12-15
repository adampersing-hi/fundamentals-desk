# Refresh report 2026-12-15

**The refresh stopped with an error, so nothing was published.**
**Publishing:** HELD: the live site still shows the last good version.

## End of the log

```
Traceback (most recent call last):
  File "/home/runner/work/fundamentals-desk/fundamentals-desk/pipeline/sp/update_tickers.py", line 21, in <module>
    if get("https://www.sec.gov/files/company_tickers.json", "raw/tickers_dl.json") and len(json.load(open("raw/tickers_dl.json"))) > 5000:
                                                                                                      ^^^^^^^^^^^^^^^^^^^^^^^^^^^
FileNotFoundError: [Errno 2] No such file or directory: 'raw/tickers_dl.json'
```
