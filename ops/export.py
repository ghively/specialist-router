"""Claims from past runs with the source text each was checked against, for labelling. Skips claims already exported.
Usage (from the router's folder, MLWIKI set): python ops/export.py <out.jsonl> [--skip earlier.jsonl ...] [--limit N]"""
import argparse
import glob
import hashlib
import json
import re
import sys

sys.path.insert(0, ".")
from specialist_router import catalog, fetch, text  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--skip", nargs="*", default=[])
ap.add_argument("--limit", type=int, default=0)
args = ap.parse_args()
words = lambda s: set(re.findall(r"[a-z0-9]{3,}", s.lower()))
done = {json.loads(x)["key"] for f in args.skip for x in open(f)}
entries, seen = catalog.entries(), {}
for f in sorted(glob.glob("out/*/results.jsonl")):
    for line in open(f):
        r = json.loads(line)
        for c in r.get("claims", []):
            key = hashlib.sha1(f"{r['id']}|{c['field']}|{c['sentence']}".encode()).hexdigest()[:12]
            if key not in done:
                seen[key] = (r["id"], c)
rows = sorted(seen.items(), key=lambda kv: kv[0])
with open(args.out, "w") as out:
    for key, (rid, c) in rows[: args.limit or None]:
        page = fetch.page(entries[rid], "out/pages") if rid in entries else None
        source = c.get("quote") or page or ""
        parts = text.chunks(source, 600)
        best = sorted(range(len(parts)), key=lambda i: -len(words(parts[i]) & words(c["sentence"])))[:3]
        out.write(json.dumps({"key": key, "id": rid, "name": c["name"], "field": c["field"], "sentence": c["sentence"],
                              "scores": c["scores"], "quote": c.get("quote", ""), "excerpt": "\n---\n".join(parts[i] for i in sorted(best)),
                              "full": (page or "")[:30000]}) + "\n")
print(len(rows[: args.limit or None]), "claims exported,", len(entries and {r for r, _ in seen.values()}), "entries")
