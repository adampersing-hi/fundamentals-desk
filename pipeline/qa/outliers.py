"""Wild-number scan: every metric for every company compared with all other companies.
A value far outside what other companies show (beyond the 1st-99th percentile range by more than that range again) is
flagged. When the value is extreme only because the number it divides by is tiny (interest coverage at a company that
barely pays interest, net debt ÷ EBITDA when EBITDA is near zero), it is real but not meaningful: listed for information.
Everything else needs a look, unless it is on the checked list (qa/checked.txt).
Usage (from the pipeline folder): python3 qa/outliers.py   Prints 'problems N'."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checked import drop_checked

tk = set(open("tickers.txt").read().split())
D = {}
for r in json.load(open("out/index.json")):
    if r["ticker"] in tk and os.path.exists(f"out/{r['ticker']}.json"):
        D[r["ticker"]] = json.load(open(f"out/{r['ticker']}.json"))

SKIP = {"fcf", "fcf-sbc", "ocf", "net-debt", "working-capital", "ffo", "altman-A", "altman-B", "altman-C", "altman-E"}  # amounts, not ratios
# what each ratio divides by (an input, or a function of the company's data), to spot tiny denominators
DENOM = {
    "coverage": "interest", "cash-conversion": "netIncome", "payout": "netIncome", "payout-fcf": "fcf", "roe": "equity",
    "debt-equity": "equity", "dupont-multiplier": "equity", "net-debt-ebitda": "ebitda", "lease-leverage": "ebitda",
    "runway": "fcf", "roic": "equity", "eps-gap": None, "opinc-growth": "opIncome", "rev-growth": "revenue",
    "ar-growth": "ar", "inv-growth": "inventory", "debt-growth": "debt", "share-count": "dilShares", "sbc-pct": "revenue",
    "gross-margin": "revenue", "op-margin": "revenue", "net-margin": "revenue", "fcf-margin": "revenue", "capex-da": "da",
    "rd-pct": "revenue", "rd-growth": "rd", "rpo-growth": "rpo", "defrev-growth": "defRevAll", "ffo-payout": "ffo",
    "book-to-bill": "revenue", "backlog-cov": "revenue", "dso": "revenue", "dio": "cogs", "dpo": "cogs", "ccc": "cogs",
}
GROWTH = {"opinc-growth", "rev-growth", "ar-growth", "inv-growth", "debt-growth", "share-count", "rd-growth", "rpo-growth", "defrev-growth"}


def tiny(d, metric, e, i, ends):
    """True when the metric's denominator is under 1% of total assets (or, for growth, last period's base is)."""
    k = DENOM.get(metric)
    if not k:
        return False
    R = d["raw"]
    assets = R.get("assets", {}).get(e) or 0
    if metric in GROWTH:
        pe = ends[i - 1] if i else None
        base = R.get(k, {}).get(pe) if pe else None
    else:
        base = R.get(k, {}).get(e)
        if base is None and k == "ebitda":
            base = R.get("ebitda", {}).get(e)
    return base is not None and assets > 0 and abs(base) < 0.01 * assets


flags, info = [], []
for k in sorted({k for d in D.values() for k in d["metrics"]} - SKIP):
    rows = sorted((v, t, e) for t, d in D.items() for e, v in (d["metrics"].get(k) or {}).items() if isinstance(v, (int, float)))
    n = len(rows)
    if n < 50:
        continue
    p1, p99 = rows[int(0.01 * n)][0], rows[int(0.99 * n)][0]
    span = p99 - p1
    for v, t, e in rows:
        if p1 - span <= v <= p99 + span:
            continue
        d = D[t]; ends = [p["end"] for p in d["periods"]]
        line = f"{t} {k} {e}: {v:.4g} (other companies mostly {p1:.3g} to {p99:.3g})"
        (info if e in ends and tiny(d, k, e, ends.index(e), ends) else flags).append(line)

flags, n_checked = drop_checked(flags)
print(f"companies {len(D)}; outliers on the checked list {n_checked}; extreme only because the divisor is tiny (for information) {len(info)}")
print("problems", len(flags))
print("\n".join(flags))
open("qa_outliers_info.txt", "w").write("\n".join(info))
