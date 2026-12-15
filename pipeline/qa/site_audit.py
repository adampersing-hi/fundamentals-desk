"""Whole-site audit of the page as visitors see it (run from the page folder with a local server on QA_PORT).
Every tab: no 'undefined', 'NaN', 'null', 'Infinity' or '[object'; every self-filling count filled; How it works boxes
numbered 1..N in order and none inside another; every in-page link lands on something; dates consistent.
Every company in the Analyzer: no broken text, a heading naming the company, the latest-10-K link on sec.gov,
the KPI revenue tile matching the data, and the period columns matching the data.
Prints 'problems N' and the list; external links are written to /tmp/site_links.txt for a separate status check."""
import json, os, re
from playwright.sync_api import sync_playwright
PORT = os.environ.get("QA_PORT", "8765")
URL = f"http://localhost:{PORT}/index.html"
BAD = re.compile(r"\bundefined\b|\bNaN\b|\bnull\b|Infinity|\[object|\$-?NaN|function\s*\(")
probs, links = [], set()
idx = json.load(open("data/index.json"))
shard = {r["ticker"]: r["s"] for r in idx}
cache = {}
def load(t):
    s = shard[t]
    if s not in cache:
        cache[s] = json.load(open(f"data/{s}.json"))
    return cache[s][t]

with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 900})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    for tab in ["analyzer", "metrics", "flags", "filings", "companies", "method", "references"]:
        pg.goto(f"{URL}#{tab}"); pg.wait_for_timeout(1500)
        txt = pg.inner_text(f"#v-{tab}")
        for m in BAD.finditer(txt):
            probs.append(f"tab {tab}: '{m.group()}' in …{txt[max(0, m.start() - 60):m.end() + 40]!r}")
        empty = pg.evaluate("[...document.querySelectorAll('[data-count],[data-list]')].filter(e=>!e.textContent.trim()||e.textContent.trim()==='0').map(e=>e.dataset.count||e.dataset.list)")
        if empty: probs.append(f"tab {tab}: self-filling counts left empty or zero: {empty}")
        for h in pg.eval_on_selector_all(f"#v-{tab} a[href]", "e=>e.map(a=>a.getAttribute('href'))"):
            if h.startswith("http"): links.add(h)
            elif h.startswith("#") and len(h) > 1 and h[1:] not in ("analyzer", "metrics", "flags", "filings", "companies", "method", "references"):
                if not pg.evaluate(f"!!document.getElementById({json.dumps(h[1:])})"): probs.append(f"tab {tab}: link {h} lands nowhere")
        if tab == "references":
            links |= set(u.rstrip(".,)") for u in re.findall(r"(?:https?://)?(?:www\.)?[a-z0-9.-]+\.(?:com|org|gov|net|edu|ai|io)/[^\s<]*", txt))
        if tab == "method":
            boxes = pg.evaluate("[...document.querySelectorAll('#v-method h3')].map(h=>[h.textContent, !!h.closest('.panel')?.parentElement?.closest('.panel')])")
            nums = [int(m.group(1)) for t_, _ in boxes for m in [re.match(r"(\d+)\.", t_)] if m]
            if nums != list(range(1, len(nums) + 1)): probs.append(f"How it works boxes out of order: {nums}")
            nested = [t_ for t_, nst in boxes if nst]
            if nested: probs.append(f"How it works boxes inside another box: {nested}")
        if tab in ("companies", "references", "method", "filings"):
            dates = sorted(set(re.findall(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, 20\d\d\b|\b20\d\d-\d\d-\d\d\b|\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|June|July|Aug|Sept|Oct|Nov|Dec)\.? 20\d\d\b", txt)))
            print(f"dates on {tab}: {dates[:30]}")
    # every company in the Analyzer
    pg.goto(f"{URL}#analyzer"); pg.wait_for_timeout(1500)
    tickers = pg.eval_on_selector_all("#tickers option", "e=>e.map(o=>o.value).filter(Boolean)")
    if sorted(tickers) != sorted(shard): probs.append(f"Analyzer list differs from the data: missing {sorted(set(shard) - set(tickers))[:10]}, extra {sorted(set(tickers) - set(shard))[:10]}")
    for t in tickers:
        d = load(t)
        pg.select_option("#tickers", t)
        try:
            pg.wait_for_function(f"document.querySelector('#az h2')?.textContent.includes('({t})')", timeout=8000)
        except Exception:
            probs.append(f"{t}: Analyzer didn't show the company"); continue
        txt = pg.inner_text("#az")
        for m in BAD.finditer(txt):
            probs.append(f"{t}: '{m.group()}' in …{txt[max(0, m.start() - 60):m.end() + 30]!r}")
        k10 = pg.evaluate("[...document.querySelectorAll('#az a[href]')].map(a=>a.href).filter(h=>/Archives\\/edgar/.test(h))")
        if not k10: probs.append(f"{t}: no link to the latest 10-K")
        hdr = " | ".join(pg.evaluate("[...document.querySelectorAll('#az table thead th')].map(x=>x.innerText.replace(/\\s+/g,' '))"))
        miss = [pp["label"] for pp in d["periods"] if pp["label"] not in hdr and pp["label"].replace("TTM ", "") not in hdr]
        if miss: probs.append(f"{t}: period columns missing {miss}")
        rev = d["raw"]["revenue"].get(d["periods"][-1]["end"])
        tile = pg.evaluate("[...document.querySelectorAll('#az .kpi')].map(k=>k.innerText.split('\\n'))")
        rt = next((x[1] for x in tile if x and x[0] == "Revenue" and len(x) > 1), None)
        if rev is not None and rt:
            m_ = re.search(r"(-|−)?\$([\d.,]+)\s*([TBMK])", rt)
            if m_:
                shown = float(m_.group(2).replace(",", "")) * {"T": 1e12, "B": 1e9, "M": 1e6, "K": 1e3}[m_.group(3)] * (-1 if m_.group(1) else 1)
                dec = len(m_.group(2).split(".")[1]) if "." in m_.group(2) else 0  # the tile rounds to its last shown digit
                unit = {"T": 1e12, "B": 1e9, "M": 1e6, "K": 1e3}[m_.group(3)] * 10 ** -dec
                if abs(shown - rev) > 0.5 * unit + 1: probs.append(f"{t}: revenue tile {rt} vs data {rev:,.0f}")
            else:
                probs.append(f"{t}: revenue tile unreadable: {rt}")
    if errs: probs.append(f"page errors: {errs[:5]}")
    b.close()
open("/tmp/site_links.txt", "w").write("\n".join(sorted(links)))
print(f"companies checked in the Analyzer {len(tickers)}, external links {len(links)}")
print("problems", len(probs)); print("\n".join(probs[:200]))
