"""Score labelled sentences with the subject check and say how many wrong ones each cut-off removes and how many right ones it costs.
Usage (router folder, MLWIKI set): python ops/subject_test.py <rows.jsonl> <out.jsonl> [--url judge-url]
Rows: {"name", "field", "sentence", "supported"}."""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, ".")
from specialist_router import catalog, fetch, write  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("rows"), ap.add_argument("out")
ap.add_argument("--url", default=json.load(open("lanes.json"))["judge"])
args = ap.parse_args()
by_name = {}
for e in catalog.entries().values():
    by_name.setdefault(e["name"], []).append(e)


def score(row):
    for e in by_name.get(row["name"], []):
        page = fetch.page(e, "out/pages") or ""
        if write.surroundings(page, row["sentence"]):
            return {**row, "subject": write.subject_score(args.url, row["name"], row["sentence"], page)}
    return {**row, "subject": None}


rows = [json.loads(x) for x in open(args.rows)]
with ThreadPoolExecutor(2) as pool:
    done = list(pool.map(score, rows))
open(args.out, "w").write("".join(json.dumps(r) + "\n" for r in done))
scored = [r for r in done if r["subject"] is not None]
right, wrong = [r for r in scored if r["supported"]], [r for r in scored if not r["supported"]]
print(len(scored), "scored,", len(done) - len(scored), "not found on a page |", len(right), "right,", len(wrong), "wrong")
for cut in (0.05, 0.2, 0.5, 0.8, 0.95):
    print(f"cut {cut}: removes {sum(r['subject'] < cut for r in wrong)}/{len(wrong)} wrong, loses {sum(r['subject'] < cut for r in right)}/{len(right)} right")
