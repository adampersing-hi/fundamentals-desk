"""Independent recomputation of the core metrics from each company's inputs, written separately from extract.py.
Also checks the latest 12 months against the latest year, that each company's data is its own (no two companies with
identical figures), and that the latest fiscal year matches the latest 10-K the tool links to.
Usage (from the pipeline folder): python3 qa/recompute.py. Prints 'problems N' and the list."""
import json, datetime as dt
tk = set(open("tickers.txt").read().split())
D = {}
for r in json.load(open("out/index.json")):
    if r["ticker"] in tk:
        try:
            D[r["ticker"]] = json.load(open(f"out/{r['ticker']}.json"))
        except FileNotFoundError:
            pass
probs, n, notes = [], 0, []  # notes: worth a glance, usually real (fast growth, acquisitions, one-time charges)


def close(a, b):
    return (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= 1e-6 + 1e-4 * abs(b))


for t, d in D.items():
    if d["financial"] or d["reit"]:
        continue
    R, M = d["raw"], d["metrics"]
    fy = [p["end"] for p in d["periods"] if p["kind"] == "FY"]
    g = lambda k, e: R.get(k, {}).get(e)
    for i, e in enumerate(fy):
        pe = fy[i - 1] if i else None
        rev, ni = g("revenue", e), g("netIncome", e)
        div = lambda a, b: None if a is None or not b else a / b
        avg = lambda k: None if not pe or g(k, e) is None or g(k, pe) is None else (g(k, e) + g(k, pe)) / 2
        exp = {
            "gross-margin": div(g("grossProfit", e), rev),
            "op-margin": div(g("opIncome", e), rev),
            "net-margin": div(ni, rev),
            "current-ratio": div(g("assetsCur", e), g("liabCur", e)),
            "fcf-margin": div(g("fcf", e), rev),
            "asset-turnover": div(rev, avg("assets")),
            "roa": div(ni, avg("assets")),
            "coverage": div(g("opIncome", e), g("interest", e)),
            "sbc-pct": div(g("sbc", e), rev),
        }
        if pe:
            exp["rev-growth"] = None if not g("revenue", pe) or rev is None else rev / g("revenue", pe) - 1
        ae = avg("equity")
        exp["roe"] = div(ni, ae) if ae and ae > 0 else None
        exp["payout"] = div(g("divPaid", e), ni) if ni and ni > 0 else None
        if g("ocf", e) is not None and g("capex", e) is not None:
            if not close(g("fcf", e), g("ocf", e) - g("capex", e)):
                probs.append(f"{t} {e} free cash flow {g('fcf', e)} ≠ operating cash flow − capex {g('ocf', e) - g('capex', e)}")
        for k, v in exp.items():
            if k not in M:
                continue
            n += 1
            got = M[k].get(e)
            if v is None and got is not None:
                continue  # the tool may have a fallback input this simple recompute doesn't (e.g. revenue − COGS)
            if not close(got, v):
                probs.append(f"{t} {k} {e}: shown {got} vs recomputed {v}")

# latest 12 months against the latest year: a flow more than 60% off the latest year usually means broken quarter math
for t, d in D.items():
    ttm = [p["end"] for p in d["periods"] if p["kind"] != "FY"]
    fy = [p["end"] for p in d["periods"] if p["kind"] == "FY"]
    if not ttm or not fy:
        continue
    T, F = ttm[-1], fy[-1]
    if T <= F:
        probs.append(f"{t} latest-12-month column ({T}) is not after the latest year ({F})")
    for k in ("revenue",) + (("opIncome",) if not d["financial"] else ()):
        a, b = d["raw"].get(k, {}).get(T), d["raw"].get(k, {}).get(F)
        if a and b and b > 0 and not 0.6 <= a / b <= 1.6:
            notes.append(f"{t} {k}: latest 12 months {a:,.0f} vs latest year {b:,.0f} ({a / b:.2f}x)")

# each company's data is its own: identical revenue series at two companies means a mixed-up company link
seen = {}
for t, d in D.items():
    key = tuple(sorted((e, v) for e, v in d["raw"].get("revenue", {}).items() if v))
    if len(key) >= 3:
        if key in seen:
            probs.append(f"{t} and {seen[key]} have identical revenue in every period")
        seen[key] = t

# latest fiscal year vs the latest 10-K the tool links to
for t, d in D.items():
    lk = d.get("last10k") or {}
    fy = [p["end"] for p in d["periods"] if p["kind"] == "FY"]
    import re
    m = re.search(r"(20\d{6})", lk.get("doc") or "")
    rd = f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:]}" if m else None  # the 10-K's document name carries its period end
    if rd and fy and not d.get("shortYear") and abs((dt.date.fromisoformat(rd) - dt.date.fromisoformat(fy[-1])).days) > 7:
        probs.append(f"{t} latest year {fy[-1]} but the linked 10-K covers {rd}")
print(f"companies {len(D)}, metric values recomputed {n}")
print(f"for information ({len(notes)}): latest 12 months far from the latest year, usually real:", "; ".join(x.split(":")[0] for x in notes))
print("problems", len(probs))
print("\n".join(probs[:300]))
