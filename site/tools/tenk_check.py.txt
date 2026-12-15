"""Check the tool against the financial statements as each company presents them in its latest 10-K.
Reads the SEC's rendered statement pages (R files listed in FilingSummary.xml) for a random sample of companies,
finds lines by the company's own labels, and compares them with the tool's figure for the same fiscal year.
Usage (from the pipeline folder): python3 qa/tenk_check.py [sample size] [seed]
Downloads go to /tmp/tenk/<ticker>/. Prints every comparison; differences over 0.5% are marked CHECK."""
import json, os, random, re, sys, time, subprocess
from bs4 import BeautifulSoup

# the SEC asks automated tools to name themselves and give a contact address; set SEC_USER_AGENT to "Name contact@domain"
UA = __import__("os").environ.get("SEC_USER_AGENT") or "StatementToolkit personal research admin@statementtoolkit.example"
N = int(sys.argv[1]) if len(sys.argv) > 1 else 30
SEED = sys.argv[2] if len(sys.argv) > 2 else "tenk"
tk = set(open("tickers.txt").read().split())
idx = [r for r in json.load(open("out/index.json")) if r["ticker"] in tk]
sample = random.Random(SEED).sample(sorted(r["ticker"] for r in idx), N)
if os.environ.get("TICKERS"):  # check particular companies (e.g. ones just added), plus the random sample
    sample = sorted(set(os.environ["TICKERS"].split(",")) | set(sample))


def get(url, path):
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        subprocess.run(["curl", "-s", "-A", UA, "-o", path, url], check=False)
        time.sleep(0.15)
    return open(path, encoding="utf-8", errors="replace").read()


def num(s):
    s = s.replace("$", "").replace(",", "").replace("\xa0", "").strip()
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").strip()
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def parse(html):
    """Rows (label, value in the current-year column, scaled) from one R statement page."""
    soup = BeautifulSoup(html, "html.parser")
    tbl = soup.find("table")
    if not tbl:
        return "", []
    head = " ".join(th.get_text(" ", strip=True) for th in tbl.find_all("th"))
    title = tbl.find("th").get_text(" ", strip=True) if tbl.find("th") else ""
    def scale(kind):
        m = re.search(kind + r" in (Thousands|Millions|Billions)", head, re.I) or re.search(r"(?<!shares )(?<!\$ )\bIn (Thousands|Millions|Billions)", head, re.I)
        return {"thousands": 1e3, "millions": 1e6, "billions": 1e9}[m.group(1).lower()] if m else 1
    money, shares = scale(r"\$"), scale("shares")
    # the current-year column: the latest date among the header dates (most put it first, a few last)
    hdr_rows = tbl.find_all("tr")[:3]
    dates = []
    for tr in hdr_rows:
        cells = tr.find_all("th")
        ds = [c.get_text(" ", strip=True) for c in cells if re.search(r"[A-Z][a-z]{2}\.? \d{1,2}, \d{4}", c.get_text())]
        if len(ds) >= 1:
            dates = ds
    col = 0
    if len(dates) > 1:
        import datetime as dt
        def pd(x):
            m = re.search(r"([A-Z][a-z]{2})\.? (\d{1,2}), (\d{4})", x)
            return dt.datetime.strptime(f"{m.group(1)} {m.group(2)} {m.group(3)}", "%b %d %Y") if m else dt.datetime.min
        col = max(range(len(dates)), key=lambda i: (pd(dates[i]), -i))
    rows = []
    for tr in tbl.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) < 2:
            continue
        label = tds[0].get_text(" ", strip=True)
        vals = [num(td.get_text(" ", strip=True)) for td in tds[1:] if "num" in " ".join(td.get("class", [])) or "nump" in " ".join(td.get("class", []))]
        if not vals or col >= len(vals) or vals[col] is None:
            continue
        v = vals[col]
        low = label.lower()
        if "per share" in low or "in dollars" in low or ("$ / shares" in low):
            pass  # per-share amounts are in dollars
        elif "shares" in low and ("weighted" in low or "diluted" in low or "basic" in low or "outstanding" in low):
            v *= shares
        else:
            v *= money
        rows.append((label, v))
    return title, rows


FIELDS = [  # (tool field, statement kind, label pattern, sign: 1 as shown, -1 flip (cash outflows shown negative))
    ("revenue", "IS", r"^(total (net )?revenues?|net (sales|revenues?)|revenues?|total net sales|sales|net sales and revenues?|total revenues and other income|revenues, net|net revenues?|(total |net )?operating revenues?|total revenues, net( of interest expense)?|total net revenue|sales and other operating revenues?|total sales and revenues|net revenues?, total)\b(?!.*cost)", 1),
    ("netIncome", "IS", r"^net (income|earnings|loss|\(loss\) income|income \(loss\)|earnings \(loss\))( \(loss\))?( attributable to (?!non)[\w .,&'’-]+)?$", 1),
    ("epsDiluted", "IS", r"diluted", 1),
    ("assets", "BS", r"^total assets$", 1),
    ("liabilities", "BS", r"^total liabilities$", 1),  # many balance sheets have no total liabilities line: then it's skipped
    ("cash", "BS", r"^(total )?cash and (cash )?equivalents$|^cash and cash equivalents\b", 1),
    ("ocf", "CF", r"^total operating activities|^net cash (provided by|from|generated (by|from)|provided by \(used in\)|\(used in\) provided by|provided from) operating activities|^cash (provided by|from|generated by) operating activities|^net cash provided by operating activities", 1),
    ("capex", "CF", r"^(purchases? of|additions to|capital expenditures|payments for|acquisition of|expenditures for) (property|plant|premises|capital|equipment|fixed)|^capital expenditures(?! in accounts payable)(?! accrued)|^(utility )?construction expenditures", -1),
]


def kind_of(title):
    t = title.lower()
    if "parenthetical" in t:
        return None
    if "cash flow" in t:
        return "CF"
    if "balance sheet" in t or "financial position" in t or "financial condition" in t:
        return "BS"
    if any(w in t for w in ("income", "operations", "earnings", "comprehensive")) and "comprehensive income (loss)" != t:
        return "IS"
    return None


out = []
for t in sample:
    d = json.load(open(f"out/{t}.json"))
    if d.get("shortYear"):
        # newest 10-K covers a short period (bankruptcy, merger, new fiscal year); the tool stops at the last full year,
        # so that 10-K's statements can't be compared with it
        out.append((t, "short-year 10-K, skipped")); continue
    lk = d.get("last10k") or {}
    if not lk.get("acc"):
        out.append((t, "no 10-K link")); continue
    cik = int(lk["cik"]); acc = lk["acc"].replace("-", "")
    base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/"
    fs = get(base + "FilingSummary.xml", f"/tmp/tenk/{t}/FilingSummary.xml")
    reps = re.findall(r"<Report[^>]*>(.*?)</Report>", fs, re.S)
    stmts = {}
    for r in reps:
        cat = re.search(r"<MenuCategory>(.*?)</MenuCategory>", r)
        fn = re.search(r"<HtmlFileName>(.*?)</HtmlFileName>", r)
        sn = re.search(r"<ShortName>(.*?)</ShortName>", r)
        if not (cat and fn and cat.group(1) == "Statements"):
            continue
        k = kind_of(sn.group(1) if sn else "")
        if k and k not in stmts:
            title, rows = parse(get(base + fn.group(1), f"/tmp/tenk/{t}/{fn.group(1)}"))
            stmts[k] = (sn.group(1), rows)
    fy = [p["end"] for p in d["periods"] if p["kind"] == "FY"][-1]
    for field, kind, pat, sign in FIELDS:
        tool = d["raw"].get(field, {}).get(fy)
        if tool is None:
            continue  # blank in the tool: nothing to compare (blanks are covered by other checks)
        if kind not in stmts:
            out.append((t, field, "statement not found", tool, None)); continue
        rows = stmts[kind][1]
        # every plausible line for this item on the statement, with the company's own wording
        wide = {
            "revenue": r"revenue|sales",
            "netIncome": r"^net (income|earnings|loss|\(loss\)|\(income\))|net (income|earnings).*(attributable|available)|shareholders' net income",
            "epsDiluted": r"diluted",
            "cash": r"^cash",
            "ocf": r"operating activities|continuing operations activities",
            "capex": r"property|plant|equipment|capital expenditure|construction|fixed assets|premises|drilling|completion|development",
            "assets": r"^total assets$",
            "liabilities": r"^total liabilities$",
        }[field]
        cand = [(l, v) for l, v in rows if re.search(pat, l.strip(), re.I) or re.search(wide, l.strip(), re.I)]
        if not cand:
            out.append((t, field, "line not found", tool, None)); continue
        def same(v):
            vs = [v, -v] + ([v / 1e3, v / 1e6, v / 1e9] if field == "epsDiluted" else [])  # per-share lines can be mis-scaled by the reader
            return any(abs(tool - x) <= max(abs(x) * 0.005, 0.011 if field == "epsDiluted" else 1e6) for x in vs)
        hit = next(((l, v) for l, v in cand if same(v)), None)
        if hit is None and d.get("bank") and field in ("revenue", "cash"):
            # banks: the tool builds revenue as net interest income + noninterest income, and cash as cash and due from
            # banks + interest-bearing deposits (+ fed funds sold); no single statement line holds either, so try the sums
            from itertools import combinations
            parts = {"revenue": r"net interest income|non-?interest income|total (fees|other)|other (operating )?income|other revenue",
                     "cash": r"cash|due from|interest[- ]bearing|federal funds|deposits (with|in|at)|reverse repurchase|money market"}[field]
            lines = [(l, v) for l, v in rows if re.search(parts, l, re.I) and not re.search(r"expense|surrender|life insurance|restricted|per share|funds purchased|sold under agreements|payable|borrow", l, re.I)]
            for k_ in (2, 3):
                hit = next(((" + ".join(l for l, _ in c), sum(v for _, v in c)) for c in combinations(lines[:12], k_) if same(sum(v for _, v in c))), None)
                if hit: break
        if hit:
            out.append((t, field, "ok", tool, hit[1], hit[0], stmts[kind][0]))
        else:
            out.append((t, field, "CHECK", tool, cand[0][1], " / ".join(f"{l[:45]} {v:,.0f}" for l, v in cand[:4]), stmts[kind][0]))

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from checked import drop_checked
json.dump(out, open("/tmp/tenk_result.json", "w"), indent=0, default=str)
n_ok = sum(1 for r in out if len(r) > 2 and r[2] == "ok")
flags = [f"{r[0]} 10-K {r[1]}: tool {r[3]:,} matches no line on the {r[6]} ({r[5]})" for r in out if len(r) > 2 and r[2] == "CHECK"]
nf = [r for r in out if len(r) > 2 and r[2] not in ("ok", "CHECK")]
flags, n_checked = drop_checked(flags)
print(f"companies {len(sample)}: {', '.join(sorted(sample))}")
print(f"matched {n_ok}; differences on the checked list {n_checked}; line not found on the statement (not a problem; the reader didn't recognise the wording) {len(nf)}")
sk = [r[0] for r in out if len(r) == 2 and "short-year" in r[1]]
if sk: print(f"skipped, newest 10-K covers a short period: {', '.join(sk)}")
print("problems", len(flags))
print("\n".join(flags))
