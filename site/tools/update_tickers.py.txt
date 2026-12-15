"""First step of every refresh: keep tickers.txt in step with the S&P 500 and the SEC.
- downloads the SEC ticker list (raw/tickers.json) and the live S&P 500 list (sp/dl/sp500.html)
- adds new S&P 500 members to tickers.txt (second share classes of a company already in the tool are skipped)
- follows ticker renames: a ticker the SEC no longer lists is swapped for the current ticker of the same company (CIK)
- notices when a ticker now belongs to a different SEC registration (CIK), which can mean the company re-registered
  under a new holding company and its older history needs linking by hand (PREDECESSORS in extract.py)
Writes out/changes.json for the refresh report. Remembers each ticker's CIK in sp/ciks.json."""
import json, os, re, html, subprocess, sys, datetime as dt
# the SEC asks automated tools to name themselves and give a contact address; set SEC_USER_AGENT to "Name contact@domain"
UA = __import__("os").environ.get("SEC_USER_AGENT") or "StatementToolkit personal research admin@statementtoolkit.example"
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.makedirs("sp/dl", exist_ok=True); os.makedirs("out", exist_ok=True); os.makedirs("raw", exist_ok=True)  # raw/ is empty on a new machine
ch = {"date": dt.date.today().isoformat(), "added": [], "renamed": [], "registrationChanged": [], "notFound": [], "problems": []}

def get(url, out, ua_flag="-H"):
    hdr = ["-H", f"User-Agent: {UA}"] if ua_flag == "-H" else ["-A", UA]
    r = subprocess.run(["curl", "-sS", "-m", "90", *hdr, "-o", out, "-w", "%{http_code}", url], capture_output=True, text=True)
    return r.stdout == "200" and os.path.exists(out) and os.path.getsize(out) > 0

# SEC ticker list
if get("https://www.sec.gov/files/company_tickers.json", "raw/tickers_dl.json") and len(json.load(open("raw/tickers_dl.json"))) > 5000:
    os.replace("raw/tickers_dl.json", "raw/tickers.json")
else:
    ch["problems"].append("SEC ticker list download failed; used the previous copy")
sec = {}
bycik = {}
for r in json.load(open("raw/tickers.json")).values():
    c = str(r["cik_str"]).zfill(10); sec[r["ticker"]] = c; bycik.setdefault(c, []).append(r["ticker"])
seccik = lambda t: sec.get(t) or sec.get(t.replace(".", "-"))

# S&P 500 list
live, livecik = {}, {}
if get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", "sp/dl/sp500_dl.html", "-A"):
    s = open("sp/dl/sp500_dl.html", encoding="utf-8").read()
    m = re.search(r'<table[^>]*id="constituents".*?</table>', s, re.S)
    cell = lambda c: html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
    rows = [[cell(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)] for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(0), re.S)] if m else []
    if rows and rows[0][:4] == ["Symbol", "Security", "GICS Sector", "GICS Sub-Industry"] and 490 <= len(rows) - 1 <= 520:
        os.replace("sp/dl/sp500_dl.html", "sp/dl/sp500.html")
        live = {r[0]: r for r in rows[1:] if len(r) >= 7}
        livecik = {t: r[6].zfill(10) for t, r in live.items()}
    else:
        ch["problems"].append("the S&P 500 list on Wikipedia didn't look right (table, columns or size changed); tickers.txt and the Companies tab were NOT updated from it")
else:
    ch["problems"].append("S&P 500 list download failed; tickers.txt and the Companies tab were NOT updated from it")

tickers = open("tickers.txt").read().split()
known = json.load(open("sp/ciks.json")) if os.path.exists("sp/ciks.json") else {}
out = []
for t in tickers:
    c = seccik(t)
    if c:
        if known.get(t) and known[t] != c:
            ch["registrationChanged"].append({"ticker": t, "oldCik": known[t], "newCik": c})
        out.append(t); known[t] = c; continue
    # not in the SEC list: follow the company (CIK) to its current ticker
    c = known.get(t)
    cands = bycik.get(c, []) if c else []
    if cands:
        new = next((x for x in cands if x.replace("-", ".") in live), cands[0]).replace("-", ".")
        if new in tickers or new in out:
            ch["renamed"].append({"old": t, "new": new, "note": "new ticker was already in the tool; old one dropped"})
        else:
            ch["renamed"].append({"old": t, "new": new}); out.append(new); known[new] = c
        known.pop(t, None)
    else:
        ch["notFound"].append(t); out.append(t)  # keep it; the report asks a person to look

# new S&P 500 members
incik = {known.get(t) for t in out}
for t in sorted(live):
    if t in out: continue
    if livecik.get(t) in incik: continue  # second share class of a company already in the tool
    c = seccik(t)
    if not c:
        ch["problems"].append(f"{t} ({live[t][1]}) joined the S&P 500 but isn't in the SEC ticker list yet; it will be added on a later refresh"); continue
    if c in incik: continue
    out.append(t); known[t] = c; incik.add(c)
    ch["added"].append({"ticker": t, "name": live[t][1], "sector": live[t][2], "industry": live[t][3]})

open("tickers.txt", "w").write("\n".join(sorted(set(out))) + "\n")
json.dump(known, open("sp/ciks.json", "w"), indent=1, sort_keys=True)
json.dump(ch, open("out/changes.json", "w"), indent=1)
print(f"tickers.txt: {len(set(out))} tickers; added {len(ch['added'])}, renamed {len(ch['renamed'])}, registration changes {len(ch['registrationChanged'])}, not found {len(ch['notFound'])}, problems {len(ch['problems'])}")
