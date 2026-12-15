"""Independent cross-check, run after extract.py. It does not use extract.py's code.
1. Random sample: re-reads key annual figures straight from the SEC companyfacts files and compares them with the tool's values.
2. All companies: recomputes every industry measure from the tool's own inputs, and scans every metric for impossible values.
Usage: python3 qa/crosscheck.py [sample size] (run from the pipeline folder). Prints 'problems N'; anything listed needs a look."""
import json, sys, glob, os, random, sys, datetime as dt
N = int(sys.argv[1]) if len(sys.argv) > 1 else 40
idx = json.load(open("out/index.json"))
tk = set(open("tickers.txt").read().split())
D = {}
for r in idx:
    if r["ticker"] in tk and os.path.exists(f"out/{r['ticker']}.json"):
        D[r["ticker"]] = json.load(open(f"out/{r['ticker']}.json"))
probs, notes = [], []

# 1. straight from companyfacts: latest fiscal year, 10-K values, latest filing wins
TAGS = {"revenue": [], "opIncome": [], "netIncome": ["NetIncomeLoss", "ProfitLoss"], "assets": ["Assets"], "ocf": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
        "epsDiluted": ["EarningsPerShareDiluted"], "equity": ["StockholdersEquity"]}
def facts(cik):
    p = f"raw/CIK{int(cik):010d}.json"
    out = {}
    for f in (p, f"raw/supp/CIK{int(cik):010d}.json"):  # companyfacts plus the backup source (filings companyfacts lacks)
        try:
            for tag, x in json.load(open(f))["facts"].get("us-gaap", {}).items():
                for u, rows in x.get("units", {}).items():
                    out.setdefault(tag, {"units": {}})["units"].setdefault(u, []).extend(rows)
        except Exception:
            pass
    return out
def days(a, b): return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days
rnd = random.Random(dt.date.today().isoformat())
sample = rnd.sample(sorted(D), min(N, len(D)))
compared = 0
for t in sample:
    d = D[t]; fy = [p["end"] for p in d["periods"] if p["kind"] == "FY"]
    if not fy: continue
    E = fy[-1]; F = facts(d["cik"])
    for key in TAGS:
        mine = d["raw"].get(key, {}).get(E)
        tag = (d["src"].get(key, {}).get(E) or "").split(" ")[0]
        if mine is None or not tag or (d["src"][key][E] or "") != tag:
            continue  # computed, combined or split-adjusted: not a straight copy of one filed value
        rows = [r for u in F.get(tag, {}).get("units", {}).values() for r in u if abs(days(r["end"], E)) <= 3 and r.get("form", "")[:4] in ("10-K", "10-Q")
                and (key in ("assets", "equity") or ("start" in r and 350 <= days(r["start"], r["end"]) <= 380))]
        if not rows: continue
        compared += 1
        tol = lambda x: max(abs(x) * 0.005, 0.011 if key == "epsDiluted" else 1)
        if not any(abs(mine - r["val"]) <= tol(r["val"]) for r in rows):
            probs.append(f"{t} {key} {E} ({tag}): tool {mine:,} not among filed values {sorted({r['val'] for r in rows})}")
notes.append(f"sample {len(sample)} companies, {compared} figures compared with companyfacts")

# 2. recompute industry measures from the tool's inputs
def close(a, b): return a is None and b is None or (a is not None and b is not None and abs(a - b) <= 1e-4 + abs(b) * 1e-4)
def div(a, b): return None if a is None or not b else a / b
for t, d in D.items():
    R, M = d["raw"], d["metrics"]; P = [p["end"] for p in d["periods"]]; ind = d.get("ind")
    if d["financial"] or d["reit"]: ind = None
    g = lambda k, e: R.get(k, {}).get(e)
    for e in P:
        exp = {}
        if ind == "freight" and M.get("op-margin", {}).get(e) is not None: exp["op-ratio"] = 1 - M["op-margin"][e]
        if ind == "hmo":
            m_ = div(g("insLoss", e), g("premiums", e)); exp["mcr"] = m_ if m_ is None or 0.6 <= m_ <= 1.5 else None  # under 60% or over 150%: costs not matched to premiums, blank
        if ind == "telecom": exp["capex-intensity"] = div(g("capex", e), g("revenue", e))
        if ind == "airline": exp["fuel-pct"] = div(g("fuel", e), g("revenue", e)); exp["labor-pct"] = div(g("labor", e), g("revenue", e))
        if ind == "pharma": exp["rd-pct"] = div(g("rd", e), g("revenue", e))
        if ind == "util": exp["ocf-debt"] = div(g("ocf", e), g("debt", e))
        if ind == "oilgas" and (g("ocf", e) or 0) > 0: exp["reinvest"] = div(g("capex", e), g("ocf", e))
        if ind == "aero": exp["backlog-cov"] = div(g("rpo", e), g("revenue", e))
        if ind == "soft":
            rg, fm = M.get("rev-growth", {}).get(e), M.get("fcf-margin", {}).get(e)
            if rg is not None and fm is not None: exp["rule40"] = rg + fm
        for k, v in exp.items():
            got = M.get(k, {}).get(e)
            if v is not None and not close(got, v): probs.append(f"{t} {k} {e}: shown {got} vs recomputed {v}")
    # measures must only exist for their own industry
    own = {"hmo": ["mcr", "dcp"], "aero": ["backlog-cov", "book-to-bill"], "soft": ["rule40", "rpo-growth", "defrev-growth"], "util": ["ocf-debt", "afudc-pct"],
           "oilgas": ["reinvest"], "freight": ["op-ratio"], "pharma": ["rd-pct", "rd-growth"], "telecom": ["capex-intensity"], "airline": ["fuel-pct", "labor-pct"]}
    for grp, ks in own.items():
        for k in ks:
            if grp != ind and any(v is not None for v in M.get(k, {}).values()): probs.append(f"{t} has {k} but isn't in group {grp}")

# 3. impossible or implausible values (fractions; days in days)
# values outside these bounds that were checked against the filings and are real (pandemic-era cruise lines and Rivian,
# Public Storage's 2022 gain on sale, Constellation's negative 2023 cash flow, The Trade Desk's gross receivables and payables)
KNOWN = {("CCL", "gross-margin"), ("NCLH", "gross-margin"), ("RIVN", "gross-margin"), ("RIVN", "op-margin"), ("RIVN", "net-margin"),
         ("PSA", "op-margin"), ("CEG", "ocf-debt"), ("TTD", "dso"), ("TTD", "dpo"), ("NCLH", "dso")}
BOUNDS = {"gross-margin": (-1, 1), "op-margin": (-20, 1), "net-margin": (-50, 5), "mcr": (0.5, 1.2), "dcp": (5, 200), "op-ratio": (0.3, 1.5),
          "fuel-pct": (0.05, 0.5), "labor-pct": (0.1, 0.7), "rd-pct": (0, 5), "capex-intensity": (0, 0.6), "ocf-debt": (-0.5, 2), "afudc-pct": (-0.5, 1.5),
          "reinvest": (0, 3), "backlog-cov": (0, 20), "book-to-bill": (-2, 6), "dso": (0, 400), "dio": (0, 2000), "dpo": (0, 2000), "tax-rate": (-5, 5),
          "combined-ratio": (0.5, 1.6), "current-ratio": (0, 50)}
for t, d in D.items():
    for k, (lo, hi) in BOUNDS.items():
        for e, v in d["metrics"].get(k, {}).items():
            if v is not None and not lo <= v <= hi and (t, k) not in KNOWN: probs.append(f"{t} {k} {e}: {v} outside {lo} to {hi}")
    # periods in order, latest FY within ~2 years, last 10-K link present
    P = [p["end"] for p in d["periods"]]
    if P != sorted(P) or len(set(P)) != len(P): probs.append(f"{t} periods out of order {P}")
    fy = [p["end"] for p in d["periods"] if p["kind"] == "FY"]
    if fy and days(fy[-1], dt.date.today().isoformat()) > 600 and not d.get("shortYear"): probs.append(f"{t} latest fiscal year {fy[-1]} is old")
    if not d.get("last10k"): probs.append(f"{t} no latest 10-K link")
    if any(c["status"] not in ("ok", "hit", "na") for c in d["checks"]): probs.append(f"{t} bad check status")
# 4. a raw input more than 5x off both of its date-neighbours while revenue held steady: the sign of a mis-picked tag
STEADY = ["revenue", "cogs", "opIncome", "sga", "rd", "da", "capex", "sbc", "ar", "inventory", "ap", "assets", "equity", "debt", "dilShares", "ppe"]
# checked against the filings and real (Dec 2026): one-time charges and impairments, and one tiny stock-pay figure
JUMP_OK = {("SW", "equity"), ("AES", "sbc"), ("CRL", "opIncome"), ("HAS", "opIncome"), ("INCY", "opIncome"), ("MRK", "opIncome"),
           ("NRG", "opIncome"), ("ON", "opIncome"), ("SJM", "opIncome"), ("STZ", "opIncome"), ("TKO", "opIncome"),
           ("AR", "opIncome"), ("CHRD", "opIncome"), ("ALK", "sbc")}  # Dec 12: Antero hedging swings, Chord impairment, Alaska as filed
for t, d in D.items():
    P = sorted(p["end"] for p in d["periods"]); R = d["raw"]
    for k in STEADY:
        s_ = R.get(k, {})
        for i in range(1, len(P) - 1):
            x, a, b = s_.get(P[i]), s_.get(P[i - 1]), s_.get(P[i + 1])
            rv = [R["revenue"].get(y) for y in P[i - 1:i + 2]]
            if not all(rv) or max(rv) / min(rv) > 1.6 or not (x and a and b) or min(x, a, b) <= 0: continue
            if ((x > 5 * a and x > 5 * b) or (x < a / 5 and x < b / 5)) and (t, k) not in JUMP_OK:
                probs.append(f"{t} {k} {P[i]}: {x:,.0f} vs neighbours {a:,.0f} and {b:,.0f}")
# 5. accounting identities a mis-picked tag breaks even when the number looks normal
IDENT_OK = {("MO", "gross profit"), ("SNPS", "gross profit")}  # Altria reports revenue incl. excise; Synopsys FY2022 gross profit was restated after a later sale, revenue was not
for t, d in D.items():
    R = d["raw"]; nonfin = not d["financial"] and not d["reit"]
    for e in [p["end"] for p in d["periods"]]:
        g = lambda k: R.get(k, {}).get(e)
        A, L, AC, LC = g("assets"), g("liabilities"), g("assetsCur"), g("liabCur")
        tests = []
        if g("debt") and L: tests.append(("debt above total liabilities", g("debt") > L * 1.01))
        if AC and A: tests.append(("current assets above total assets", AC > A * 1.001))
        if LC and L: tests.append(("current liabilities above total liabilities", LC > L * 1.001))
        for k in ("cash", "ar", "inventory"):
            if AC and g(k): tests.append((f"{k} above current assets", g(k) > AC * 1.01))
        if A and g("goodwill"): tests.append(("goodwill above total assets", g("goodwill") > A))
        rv, cg, gp = g("revenue"), g("cogs"), g("grossProfit")
        if rv and cg and gp and nonfin: tests.append(("gross profit", abs(rv - cg - gp) > 0.02 * rv))
        dps, dp, sh = g("divPerShare"), g("divPaid"), g("basicShares") or g("dilShares")
        if dps and dp and sh and dp > 1e8: tests.append(("dividend per share vs dividends paid", not 0.5 <= dps * sh / dp <= 2))
        for name, bad in tests:
            if bad and (t, name) not in IDENT_OK: probs.append(f"{t} {e}: {name}")
# 6. cash plus short-term investments against the company's own tagged total (a missing investments label, like
# Zscaler's, leaves the tool's sum short)
for t, d in D.items():
    if d["financial"]:
        continue
    F = facts(d["cik"])
    own = {}
    for u in F.get("CashCashEquivalentsAndShortTermInvestments", {}).get("units", {}).values():
        for r in u:
            if r.get("form", "")[:4] in ("10-K", "10-Q") and "start" not in r:
                if r["end"] not in own or r["filed"] > own[r["end"]][1]:
                    own[r["end"]] = (r["val"], r["filed"])
    for e in [p["end"] for p in d["periods"]]:
        mine = d["raw"].get("cashAll", {}).get(e)
        cash_ = d["raw"].get("cash", {}).get(e)
        # only the clear case is checked: the company's own total equals its cash, so the tool's figure should too
        if mine and e in own and cash_ and abs(own[e][0] - cash_) <= 0.01 * cash_ and abs(mine - own[e][0]) > 0.05 * own[e][0]:
            probs.append(f"{t} cash plus short-term investments {e}: tool {mine:,.0f} vs the company's own total {own[e][0]:,.0f}")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checked import drop_checked
probs, n_checked = drop_checked(probs)
print("\n".join(notes) + f"; flags on the checked list {n_checked}"); print("problems", len(probs)); print("\n".join(probs[:200]))
