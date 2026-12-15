"""Build out/companies.json: S&P 500 membership and GICS sector/industry for every company in the tool.
Reads the live S&P 500 constituent list on Wikipedia each run. Companies not on that list use
sp/gics_fallback.json (industry we assigned); a company that drops off the list is added there
automatically with its last known classification."""
import re, html, json, subprocess, datetime as dt, sys, os
# the SEC asks automated tools to name themselves and give a contact address; set SEC_USER_AGENT to "Name contact@domain"
UA = __import__("os").environ.get("SEC_USER_AGENT") or "StatementToolkit personal research admin@statementtoolkit.example"
URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
os.makedirs("sp/dl", exist_ok=True)
# sp/update_tickers.py (the first refresh step) downloads the list and only keeps it if it looks right
if not os.path.exists("sp/dl/sp500.html") or dt.date.fromtimestamp(os.path.getmtime("sp/dl/sp500.html")) < dt.date.today():
    print("NOTE: no fresh S&P 500 list today (see out/changes.json); using the last good copy")
s = open("sp/dl/sp500.html", encoding="utf-8").read()
m = re.search(r'<table[^>]*id="constituents".*?</table>', s, re.S)
if not m: sys.exit("constituents table not found; companies.json NOT updated")
cell = lambda c: html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
rows = [[cell(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)] for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(0), re.S)]
if rows[0][:4] != ["Symbol", "Security", "GICS Sector", "GICS Sub-Industry"]: sys.exit(f"unexpected columns {rows[0][:4]}; NOT updated")
live = {r[0]: (r[2], r[3]) for r in rows[1:] if len(r) >= 4}
livecik = {r[0]: r[6] for r in rows[1:] if len(r) >= 7}
livename = {r[0]: r[1] for r in rows[1:]}
if not 490 <= len(live) <= 520: sys.exit(f"list has {len(live)} rows, expected ~503; NOT updated")
tk = set(open("tickers.txt").read().split())
idx = [c for c in json.load(open("out/index.json")) if c["ticker"] in tk]  # drop renamed or removed tickers
fb = json.load(open("sp/gics_fallback.json"))
prev = json.load(open("out/companies.json"))["companies"] if os.path.exists("out/companies.json") else {}
co, notes = {}, []
for c in idx:
    t = c["ticker"]
    if t in live: co[t] = [*live[t], True, False]
    else:
        if t not in fb:
            if t in prev: fb[t] = prev[t][:2]; notes.append(f"{t} is no longer on the S&P 500 list; kept its last classification")
            else: fb[t] = ["Not classified", "Not classified"]; notes.append(f"{t} is not on the S&P 500 list and has no assigned industry: add it to sp/gics_fallback.json")
        co[t] = [*fb[t], False, True]
    if t in prev and prev[t][2] != co[t][2]: notes.append(f"{t} S&P 500 membership changed: {prev[t][2]} -> {co[t][2]}")
json.dump(fb, open("sp/gics_fallback.json", "w"), indent=1)
prevnames = (json.load(open("out/companies.json")).get("names", {}) if os.path.exists("out/companies.json") else {})
# names: the S&P 500 list's, else our own (sp/names.json), else the SEC's tidied (it stores many in capitals: "HEXCEL CORP /DE/")
override = json.load(open("sp/names.json")) if os.path.exists("sp/names.json") else {}
def tidy(n):
    if not n or n != n.upper(): return n
    n = re.sub(r"\s*/[A-Z]{2,3}/?\s*$", "", n).strip()
    fix = {"INC": "Inc", "INC.": "Inc.", "CORP": "Corp", "CORP.": "Corp.", "CO": "Co", "CO.": "Co.", "LTD": "Ltd", "PLC": "plc", "LLC": "LLC", "LP": "LP", "N.V.": "N.V."}
    def word(w):
        core = w.rstrip(",")
        out = fix.get(core) or (core if len(core) <= 3 else "/".join(x.capitalize() for x in core.split("/")))
        return out + w[len(core):]
    return " ".join(word(w) for w in n.split())
names = {c["ticker"]: livename.get(c["ticker"]) or override.get(c["ticker"]) or (prevnames.get(c["ticker"]) if prevnames.get(c["ticker"]) != (prevnames.get(c["ticker"]) or "").upper() else None) or tidy(c["name"]) for c in idx}
# S&P 500 companies not in the tool yet (no 10-K filed), and extra share classes of companies already in it
pend = {t: v for t, v in (json.load(open("out/pending.json")) if os.path.exists("out/pending.json") else {}).items() if t in tk}
pending = {t: [livename.get(t) or v["name"], *live.get(t, ("Not classified", "Not classified")), v["reason"]] for t, v in pend.items()}
toolcik = {livecik[t]: t for t in co if t in livecik}
classes = {t: toolcik[livecik[t]] for t in live if t not in co and t not in pending and livecik.get(t) in toolcik}
missing = [t for t in live if t not in co and t not in pending and t not in classes]
if missing: notes.append(f"on the S&P 500 list but not in the tool: {', '.join(sorted(missing))} (add them to tickers.txt)")
out = {"updated": max(c["fetched"] for c in idx), "listRead": dt.date.today().isoformat(), "companies": co, "pending": pending, "classes": classes, "listSize": len(live), "names": names}
json.dump(out, open("out/companies.json", "w"), separators=(",", ":"))
print(f"companies.json: {len(co)} companies, {sum(v[2] for v in co.values())} in the S&P 500, list read {out['listRead']}")
for n in notes: print("NOTE:", n)
