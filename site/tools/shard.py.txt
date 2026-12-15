"""Pack the per-company data files (out/TICKER.json) into shards of 10 companies (data/c01.json, ...) for the page.
The artifact host allows at most 512 files, so one file per company no longer fits. index.json records each company's shard."""
import os, json, glob, os, sys
dest = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "toolkit", "data")
SIZE = 10
os.makedirs(dest, exist_ok=True)
tk = set(open("tickers.txt").read().split())
idx = sorted((r for r in json.load(open("out/index.json")) if r["ticker"] in tk), key=lambda r: r["ticker"])  # renamed or removed tickers drop out
for f in glob.glob(os.path.join(dest, "*.json")):
    os.remove(f)  # rebuild the folder from scratch so no stale per-company or shard files linger
for n, i in enumerate(range(0, len(idx), SIZE), 1):
    shard = f"c{n:02d}"
    pack = {}
    for r in idx[i:i + SIZE]:
        pack[r["ticker"]] = json.load(open(f"out/{r['ticker']}.json"))
        r["s"] = shard
    json.dump(pack, open(os.path.join(dest, shard + ".json"), "w"), separators=(",", ":"))
json.dump(idx, open(os.path.join(dest, "index.json"), "w"), indent=1)
os.system(f"cp out/companies.json {dest}/")
print(f"{len(idx)} companies in {n} shards of up to {SIZE}")
