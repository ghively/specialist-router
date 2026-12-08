"""Collect the claims the gate released and re-check each one against its cached page: the sentence's words must be in the page
in order, ignoring case, markup, spacing and punctuation. Anything that fails is dropped and counted. The cached copy is the one the
sentence was picked from, so this catches faults in the chain, not later changes to the live page. Writes <results>/released.jsonl and a line in
out/health.jsonl. Usage (router folder, MLWIKI set): python ops/release.py [--results out/run-extractive] [--min 0.95]"""
import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")
from specialist_router import catalog, fetch  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--results", default="out/run-extractive")
ap.add_argument("--min", type=float, default=0.95)
args = ap.parse_args()
squash = lambda s: " ".join(re.findall(r"[a-z0-9]+", re.sub(r"<[^>]+>|\]\([^)]*\)", " ", s).lower()))  # words only: markup and spacing do not count
entries, kept, dropped, total = catalog.entries(), [], 0, 0
for line in (Path(args.results) / "results.jsonl").read_text().splitlines():
    record = json.loads(line)
    page = squash(fetch.page(entries[record["id"]], "out/pages") or "") if record["id"] in entries else ""
    for c in record.get("claims", []):
        total += 1
        scores = c.get("scores") or {}
        # older records were gated at a lower cut, and without the subject check the "when" fields need
        if (c.get("verdict") != "release" or ("small" not in scores and (scores.get("judge") or 0) < args.min)
                or (c["field"] != "how_it_works" and scores.get("subject") is None)):
            continue
        if squash(c["sentence"]) in page:
            kept.append({"id": record["id"], "field": c["field"], "sentence": c["sentence"], "score": round(scores.get("small", scores.get("judge")), 3)})
        else:
            dropped += 1
(Path(args.results) / "released.jsonl").write_text("".join(json.dumps(r) + "\n" for r in kept))
report = {"claims": total, "released": len(kept), "dropped_not_in_page": dropped, "entries": len({r["id"] for r in kept}),
          "when": time.strftime("%Y-%m-%d %H:%M")}
with open("out/health.jsonl", "a") as f:
    f.write(json.dumps(report) + "\n")
print(report)
