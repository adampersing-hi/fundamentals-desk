import json, sys, time, subprocess, os, datetime as dt
# Downloads each company's SEC data into raw/: companyfacts (CIK*.json), submissions (sub*.json), and any older
# submissions pages (raw/subfiles) that cover the last 3 years, which the late-filing check reads.
# the SEC asks automated tools to name themselves and give a contact address; set SEC_USER_AGENT to "Name contact@domain"
UA = __import__("os").environ.get("SEC_USER_AGENT") or "StatementToolkit personal research admin@statementtoolkit.example"
bad = []

def get(url, out):
    r = subprocess.run(["curl", "-sS", "-m", "90", "-H", f"User-Agent: {UA}", "-o", out, "-w", "%{http_code}", url], capture_output=True, text=True)
    time.sleep(0.15)
    ok = r.stdout == "200" and os.path.exists(out) and os.path.getsize(out) > 0
    if not ok: bad.append((url, r.stdout))
    return ok

os.makedirs("raw/subfiles", exist_ok=True)
# raw/tickers.json (the SEC ticker list) is downloaded by sp/update_tickers.py, the first refresh step
m = {r["ticker"]: str(r["cik_str"]).zfill(10) for r in json.load(open("raw/tickers.json")).values()}
# a ticker the SEC no longer lists (acquired, delisted) keeps its last known company ID from sp/ciks.json, so the run
# carries on and the report asks a person whether to keep the company
_known = json.load(open("sp/ciks.json")) if os.path.exists("sp/ciks.json") else {}
cutoff = (dt.date.today() - dt.timedelta(days=3 * 365 + 30)).isoformat()
# companies that moved to a new SEC registration: their old registration's history is downloaded too
_pred = {k: v for k, v in json.load(open("sp/predecessors.json")).items() if not k.startswith("_")} if os.path.exists("sp/predecessors.json") else {}
for t in sys.argv[1:]:
    c = m.get(t) or m.get(t.replace(".", "-")) or _known.get(t)  # the SEC writes class shares with a dash (BRK-B)
    if not c: bad.append((t, "ticker not in SEC list")); continue
    for k, ck in enumerate([c] + _pred.get(t, [])):
        ok_ = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{ck}.json", f"raw/CIK{ck}.json")
        if k and not ok_: bad.append((t, f"old registration {ck} not downloaded"))
        if get(f"https://data.sec.gov/submissions/CIK{ck}.json", f"raw/sub{ck}.json"):
            for fx in json.load(open(f"raw/sub{ck}.json")).get("filings", {}).get("files", []):
                if fx.get("filingTo", "") >= cutoff:
                    get("https://data.sec.gov/submissions/" + fx["name"], "raw/subfiles/" + fx["name"])
json.dump(bad, open("out/fetch_bad.json", "w"), indent=1)  # read by report.py
print("done", len(sys.argv) - 1, "bad:", bad)
