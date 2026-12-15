"""Last step of every refresh: compare the new data with the previous run (out_prev/) and write out/refresh_report.md
(plus .json), listing anything a person should look at. Runs without any judgment of its own: it only flags."""
import json, glob, os, re, datetime as dt
today = dt.date.today()
J = lambda p, d=None: json.load(open(p)) if os.path.exists(p) else d
def load_dir(d):
    out = {}
    for f in glob.glob(f"{d}/*.json"):
        x = J(f)
        if isinstance(x, dict) and "ticker" in x and "periods" in x: out[x["ticker"]] = x
    return out
new, old = load_dir("out"), load_dir("out_prev")
tk = open("tickers.txt").read().split()
new = {t: d for t, d in new.items() if t in tk}
ch = J("out/changes.json", {}); bad = J("out/fetch_bad.json", [])
comp, compp = J("out/companies.json", {}), J("out_prev/companies.json", {})
look, info = [], []  # (title, [lines])
def sec(lst, title, lines):
    if lines: lst.append((title, lines))

# 1. lists and downloads
sec(look, "Download or list problems", ch.get("problems", []) + [f"{u}: {c}" for u, c in bad])
# a company kept on purpose after it left the SEC's ticker list is on qa/checked.txt as "TICKER | not-listed | reason"
import sys as _sys; _sys.path.insert(0, "qa")
from checked import is_checked as _is_checked
_nf = ch.get("notFound", [])
sec(look, "Tickers the SEC no longer lists (couldn't follow to a new ticker): check whether the company was acquired or delisted, then remove it from tickers.txt or fix the ticker; to keep its last figures, add \"TICKER | not-listed | reason\" to qa/checked.txt",
    [t for t in _nf if not _is_checked(f"{t} not-listed")])
sec(info, "Kept after leaving the SEC's ticker list (taken private or delisted): figures stop at its last filing",
    [t for t in _nf if _is_checked(f"{t} not-listed")])
sec(look, "Ticker now belongs to a different SEC registration: the company may have re-registered under a new holding company. Its older years may be missing until the old registration is added to sp/predecessors.json",
    [f"{r['ticker']}: CIK {r['oldCik']} → {r['newCik']}" for r in ch.get("registrationChanged", [])])
log = open("ext_last.log").read().splitlines() if os.path.exists("ext_last.log") else []
sec(look, "Extraction errors", [l for l in log if " ok " not in l and "skipped:" not in l and l.strip()])
gone = sorted(set(old) - set(new) - {r["old"] for r in ch.get("renamed", [])})
sec(look, "Companies that disappeared from the tool", gone)
for n in comp.get("notes", []): pass
uncl = [t for t, v in comp.get("companies", {}).items() if v[0] == "Not classified"]
sec(look, "Companies with no sector or industry: add them to sp/gics_fallback.json", uncl)
# industry groups (sp/gics.py): a group with no companies usually means S&P renamed a GICS industry, so its section silently stops showing
import sys; sys.path.insert(0, "sp")
try:
    from gics import GROUPS
    IND_SECTION = {"hmo", "aero", "soft", "util", "oilgas", "freight", "semi", "pharma", "telecom", "airline"}  # groups with an Analyzer section
    used = {d.get("ind") for d in new.values()}
    sec(look, "Industry groups with no companies: S&P may have renamed a GICS industry. Add the new name to GROUPS in sp/gics.py",
        sorted(g for g in set(GROUPS) | IND_SECTION if g not in used))
    tc = lambda d, a: d.get("ind") != a.get("ind")
    sec(info, "Companies whose industry group changed", [f"{t}: {old[t].get('ind')} → {d.get('ind')}" for t, d in sorted(new.items()) if t in old and tc(d, old[t])])
except Exception as e:
    look.append(("Industry group check didn't run", [repr(e)]))

# 2. data changes for companies in both runs
typ = lambda d: "bank" if d["bank"] else "P&C insurer" if d["pc"] else "REIT" if d["reit"] else "other financial" if d["financial"] else "manufacturer" if d["mfr"] else "non-manufacturer" if d["z2"] else "utility/other"
tchg, back, lost, restated, moved, flagchg = [], [], [], [], 0, 0
for t in sorted(set(new) & set(old)):
    a, b = new[t], old[t]
    if typ(a) != typ(b): tchg.append(f"{t}: {typ(b)} → {typ(a)}")
    pa, pb = [p["end"] for p in a["periods"]], [p["end"] for p in b["periods"]]
    if pa[-1] < pb[-1]: back.append(f"{t}: latest period {b['periods'][-1]['label']} → {a['periods'][-1]['label']}")
    elif pa[-1] > pb[-1]: moved += 1
    keep = set(pa) & set(pb)
    for k, v in b["raw"].items():
        for e in keep:
            x, y = v.get(e), a["raw"].get(k, {}).get(e)
            if x is not None and y is None: lost.append(f"{t} {k} {e}")
            elif x and y is not None and abs(y - x) / abs(x) > 0.05 and k in ("revenue", "netIncome", "ocf", "equity", "assets"):
                restated.append(f"{t} {k} {e}: {x:,.0f} → {y:,.0f}")
    cb = {c["id"]: c["status"] for c in b["checks"]}; flagchg += sum(1 for c in a["checks"] if cb.get(c["id"]) != c["status"])
sec(look, "Company type changed (this changes which metrics and red flags it gets)", tchg)
sec(look, "Latest period moved backward", back)
sec(look, f"Figures that disappeared for a period still shown ({len(lost)})", lost[:60] + ([f"... and {len(lost) - 60} more"] if len(lost) > 60 else []))
stale = [f"{t}: latest {d['periods'][-1]['label']} (period ended {d['periods'][-1]['end']})" for t, d in sorted(new.items())
         if (today - dt.date.fromisoformat(d["periods"][-1]["end"])).days > 455 and not d.get("shortYear")]
sec(look, "Data more than 15 months old with no explanation: the company may have stopped filing (acquired, delisted) or filed late", stale)
sec(info, f"Figures restated by more than 5% for the same period ({len(restated)}): usually a company restating or reclassifying; worth a glance if large",
    restated[:40] + ([f"... and {len(restated) - 40} more"] if len(restated) > 40 else []))

# 3. QA results
for name, must in (("qa_all", ["bad []", "missing card ids set()"]), ("metric_audit", ["problems 0", "errors []"]), ("flaglinks", ["problems 0", "errors []"]), ("crosscheck", ["problems 0"]), ("recompute", ["problems 0"]), ("outliers", ["problems 0"]), ("tenk", ["problems 0"]), ("site_audit", ["problems 0"])):
    p = "qa_all.log" if name == "qa_all" else f"qa_{name}.log"
    if os.path.exists(p):
        txt = open(p).read()
        okq = all(m in txt for m in must) and "Traceback" not in txt
        if not okq:
            ln = txt.strip().splitlines()
            k = next((i for i, l in enumerate(ln) if l.startswith("problems ")), None)
            # the check's summary line, then each flag (up to 40); otherwise the end of its log
            shown = (ln[max(0, k - 1):k + 41] + ([f"... and {len(ln) - k - 41} more in qa_{name}.log"] if len(ln) > k + 41 else [])) if k is not None else ln[-15:]
            look.append((f"QA check {name} reported problems: each item is a real number to add to qa/checked.txt, or an error to fix", shown))
    else:
        look.append((f"QA check {name} didn't run", [p]))

# 4. for information
sec(info, "Joined the S&P 500 and added to the tool", [f"{r['ticker']} {r['name']} ({r['industry']})" for r in ch.get("added", [])])
sec(info, "Ticker renames followed", [f"{r['old']} → {r['new']}" + (f" ({r['note']})" if r.get("note") else "") for r in ch.get("renamed", [])])
cp, cn = compp.get("companies", {}), comp.get("companies", {})
sec(info, "S&P 500 membership changes (companies stay in the tool either way)", [f"{t}: {'joined' if cn[t][2] else 'left'}" for t in sorted(cn) if t in cp and cp[t][2] != cn[t][2]])
sec(info, "S&P 500 companies waiting for their first 10-K (listed on the Companies tab)", [f"{t} {v[0]}" for t, v in comp.get("pending", {}).items()])
sec(info, "Figures stop at the last full year because the newest annual report covers less than a year (explained in the Analyzer)",
    [f"{t}: {d['shortYear']['form']} for the period ending {d['shortYear']['periodEnd']}" for t, d in sorted(new.items()) if d.get("shortYear")])
short = [f"{t} ({sum(p['kind'] == 'FY' for p in d['periods'])} years)" for t, d in sorted(new.items()) if sum(p["kind"] == "FY" for p in d["periods"]) < 3]
sec(info, "Companies with fewer than 3 fiscal years (new listings, spinoffs or re-registrations)", short)
info.append(("Summary", [f"{len(new)} companies; {moved} moved to a newer period; {flagchg} red-flag results changed; {len(set(new) - set(old))} new to the tool"]))

md = [f"# Refresh report {today.isoformat()}", "", f"**{'Nothing needs a look.' if not look else str(len(look)) + ' item(s) need a look.'}**", ""]
for title, lst in (("Needs a look", look), ("For information", info)):
    md += [f"## {title}", ""] + (["None."] if not lst else [])
    for h, lines in lst: md += [f"**{h}**", ""] + [f"- {l}" for l in lines] + [""]
open("out/refresh_report.md", "w").write("\n".join(md))
json.dump({"date": today.isoformat(), "needsLook": look, "info": info}, open("out/refresh_report.json", "w"), indent=1)
print("\n".join(md[:3])); print("report: out/refresh_report.md")
