"""Fetch pages for many catalog entries and write rule-made training pairs. Entries kept for testing the gate are left out.
Usage (MLWIKI set): python ops/build_pairs.py <out.jsonl> [--entries 1500]"""
import argparse
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, ".")
from specialist_router import catalog, fetch, fit, parse, traindata  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--entries", type=int, default=1500)
args = ap.parse_args()
entries = catalog.entries()
keys = [k for k in sorted(entries) if fit.bucket(k, 10) >= 3]  # buckets 0-2 are the gate's held-out sources
random.Random(7).shuffle(keys)


def read(key):
    try:
        page = fetch.page(entries[key], "out/pages")
    except Exception:
        return None
    if not page or len(page) < 500:
        return None
    return key, entries[key]["name"], [s["text"] for s in parse.page(page)["sections"] if len(s["text"]) > 60][:30]


with ThreadPoolExecutor(6) as pool:
    sources = [s for s in pool.map(read, keys[: args.entries]) if s]
rows = traindata.pairs(sources)
with open(args.out, "w") as f:
    f.write("".join(json.dumps(r) + "\n" for r in rows))
print(len(sources), "pages,", len(rows), "pairs,", sum(r["label"] for r in rows), "true")
