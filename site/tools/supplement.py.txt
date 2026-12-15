"""Backup source for filings the SEC's combined data feed (companyfacts) is missing.

For each company, find 10-Q and 10-K filings that the SEC lists as filed (with XBRL data) but that don't
appear in the company's companyfacts feed yet. Download each filing's own XBRL data file from EDGAR,
read its company-wide facts (no segment breakdowns), and save them in companyfacts format to
raw/supp/CIK##########.json, which extract.py merges in.

Usage: python3 supplement.py TICKER [TICKER ...]
"""
import datetime as dt, json, os, re, subprocess, sys, time
import xml.etree.ElementTree as ET

# the SEC asks automated tools to name themselves and give a contact address; set SEC_USER_AGENT to "Name contact@domain"
UA = __import__("os").environ.get("SEC_USER_AGENT") or "StatementToolkit personal research admin@statementtoolkit.example"
XBRLI = "{http://www.xbrl.org/2003/instance}"
os.makedirs("raw/xbrl", exist_ok=True)
os.makedirs("raw/supp", exist_ok=True)


def get(url, out=None):
    args = ["curl", "-sS", "-m", "120", "-H", f"User-Agent: {UA}", "-w", "%{http_code}"]
    args += (["-o", out] if out else ["-o", "-"]) + [url]
    r = subprocess.run(args, capture_output=True)
    time.sleep(0.15)
    if out:
        return r.stdout.decode()[-3:] == "200"
    body, code = r.stdout[:-3], r.stdout[-3:].decode()
    return body if code == "200" else None


def instance_name(cik_int, acc_nd):
    """The filing's XBRL data file: the extracted inline-XBRL instance (_htm.xml), or a plain instance .xml."""
    body = get(f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nd}/index.json")
    if not body:
        return None
    names = [i["name"] for i in json.loads(body)["directory"]["item"]]
    htm = [n for n in names if n.endswith("_htm.xml")]
    if htm:
        return htm[0]
    plain = [n for n in names if n.endswith(".xml") and n != "FilingSummary.xml"
             and not re.search(r"_(cal|def|lab|pre|ref)\.xml$", n)]
    return plain[0] if plain else None


def parse(path, form, filed, accn):
    """Company-wide numeric facts from an XBRL instance, as {namespace: {tag: {"units": {unit: [fact, ...]}}}}."""
    root = ET.parse(path).getroot()
    ctx, units = {}, {}
    for c in root.iter(XBRLI + "context"):
        if c.find(f"{XBRLI}entity/{XBRLI}segment") is not None or c.find(XBRLI + "scenario") is not None:
            continue  # segment or scenario breakdown, not a company-wide figure
        p = c.find(XBRLI + "period")
        inst = p.find(XBRLI + "instant")
        if inst is not None:
            ctx[c.get("id")] = {"end": inst.text.strip()}
        else:
            ctx[c.get("id")] = {"start": p.find(XBRLI + "startDate").text.strip(), "end": p.find(XBRLI + "endDate").text.strip()}
    for u in root.iter(XBRLI + "unit"):
        m = lambda el: el.text.strip().split(":")[-1]
        div = u.find(XBRLI + "divide")
        if div is not None:
            units[u.get("id")] = m(div.find(f"{XBRLI}unitNumerator/{XBRLI}measure")) + "/" + m(div.find(f"{XBRLI}unitDenominator/{XBRLI}measure"))
        else:
            units[u.get("id")] = m(u.find(XBRLI + "measure"))
    out = {"us-gaap": {}, "dei": {}}
    seen = set()
    for el in root:
        cref, uref = el.get("contextRef"), el.get("unitRef")
        if not cref or not uref or cref not in ctx or uref not in units:
            continue
        ns = el.tag[1:].split("}")[0]
        tax = "us-gaap" if "fasb.org/us-gaap" in ns else "dei" if "xbrl.sec.gov/dei" in ns else None
        if not tax or el.get("{http://www.w3.org/2001/XMLSchema-instance}nil") == "true" or el.text is None:
            continue
        try:
            val = float(el.text.strip())
        except ValueError:
            continue
        val = int(val) if val.is_integer() else val
        tag = el.tag.split("}")[1]
        key = (tax, tag, cref, uref)
        if key in seen:
            continue
        seen.add(key)
        fact = dict(ctx[cref]); fact.update({"val": val, "accn": accn, "form": form, "filed": filed})
        out[tax].setdefault(tag, {"units": {}})["units"].setdefault(units[uref], []).append(fact)
    return out


def run(tickers):
    m = {r["ticker"]: str(r["cik_str"]).zfill(10) for r in json.load(open("raw/tickers.json")).values()}
    report = []
    # a ticker the SEC no longer lists (acquired, delisted) keeps its last known company ID from sp/ciks.json, so the run
    # carries on and the report asks a person whether to keep the company
    _known = json.load(open("sp/ciks.json")) if os.path.exists("sp/ciks.json") else {}
    for t in tickers:
        cik = m.get(t) or m.get(t.replace(".", "-")) or _known.get(t)  # SEC writes class shares with a dash (BRK-B)
        if not cik or not os.path.exists(f"raw/CIK{cik}.json"): report.append((t, "no SEC data")); continue
        cf = json.load(open(f"raw/CIK{cik}.json"))["facts"]
        # every 10-K / 10-KT / 10-Q of the last 6 years whose filing number isn't in the SEC's combined feed
        # (the feed can skip a filing in the middle, not just the newest ones)
        have = {f.get("accn") for ns in cf.values() for v in ns.values() for u in v["units"].values() for f in u}
        cutoff = (dt.date.today() - dt.timedelta(days=6 * 365)).isoformat()
        r = json.load(open(f"raw/sub{cik}.json"))["filings"]["recent"]
        missing = [(r["filingDate"][i], r["form"][i], r["accessionNumber"][i]) for i, f in enumerate(r["form"])
                   if f in ("10-K", "10-KT", "10-Q") and r["isXBRL"][i] and r["filingDate"][i] >= cutoff and r["accessionNumber"][i] not in have]
        supp_path = f"raw/supp/CIK{cik}.json"
        if not missing:
            if os.path.exists(supp_path):
                os.remove(supp_path)  # the SEC feed has caught up; the backup is no longer needed
            continue
        merged, used = {"us-gaap": {}, "dei": {}}, []
        for filed, form, accn in sorted(missing):
            nd = accn.replace("-", "")
            local = f"raw/xbrl/{cik}-{nd}.xml"
            if not os.path.exists(local):
                name = instance_name(int(cik), nd)
                if not name or not get(f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{nd}/{name}", local):
                    report.append((t, accn, "could not download")); continue
            try:
                facts = parse(local, form, filed, accn)
            except ET.ParseError as e:
                report.append((t, accn, f"could not read: {e}")); continue
            for tax, tags in facts.items():
                for tag, v in tags.items():
                    for u, fs in v["units"].items():
                        merged[tax].setdefault(tag, {"units": {}})["units"].setdefault(u, []).extend(fs)
            used.append({"accn": accn, "form": form, "filed": filed})
        if not used:
            if os.path.exists(supp_path):
                os.remove(supp_path)
            continue
        json.dump({"filings": used, "facts": merged}, open(supp_path, "w"))
        report.append((t, ", ".join(f'{u["form"]} {u["filed"]}' for u in used), "added from filing data"))
    return report


if __name__ == "__main__":
    for line in run(sys.argv[1:]):
        print(*line)
