"""Score labelled claims again, handing every checker the evidence the chain now selects, and compare with the old scores.
Usage: python ops/rescore.py --claims a.jsonl [b.jsonl] --labels a.jsonl [b.jsonl] --out rescored.jsonl [--lanes lanes.json]"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from specialist_router import engine, llm  # noqa: E402
from specialist_router.steps import claims as steps  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--claims", nargs="+", required=True)
ap.add_argument("--labels", nargs="+", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--lanes", default="lanes.json")
args = ap.parse_args()
team = engine.Team(json.loads(Path(args.lanes).read_text()))
labels = {r["key"]: r for f in args.labels for r in map(json.loads, open(f))}
rows = [r for f in args.claims for r in map(json.loads, open(f)) if r["key"] in labels]
members = ["bge_small", "hhem", "lettuce", "tamarillo", "judge"] + (["verifier"] if "verifier" in team.lanes else [])
def rescore(r):
    claim = {"name": r["name"], "sentence": r["sentence"],
             "source": steps.source_of({"page": r["full"] or r["quote"]}, {"sentence": r["sentence"], "quote": r["quote"]})}
    ask = lambda m: team.call(m, lambda url: llm.supported(url, claim["name"], claim["sentence"], claim["source"])) if m == "judge" \
        else team.worker(m, claim)
    with ThreadPoolExecutor(len(members)) as inner:  # the members are separate processes, so they work side by side
        new = dict(zip(members, inner.map(ask, members)))
    return {**r, "old_scores": r["scores"], "scores": new}


with ThreadPoolExecutor(2) as pool, open(args.out, "w") as out:
    for done in pool.map(rescore, rows):
        out.write(json.dumps(done) + "\n")
        out.flush()


def power(key, member):
    scored = [json.loads(x) for x in open(args.out)]
    pos = [r[key][member] for r in scored if labels[r["key"]]["supported"] and r[key].get(member) is not None]
    neg = [r[key][member] for r in scored if not labels[r["key"]]["supported"] and r[key].get(member) is not None]
    return round(sum((a > b) + 0.5 * (a == b) for a in pos for b in neg) / max(len(pos) * len(neg), 1), 3)


print(len(rows), "claims. Ranking power, old hand-off -> new:")
for m in members:
    print(f"  {m:10} {power('old_scores', m) if m != 'verifier' else '-'} -> {power('scores', m)}")
