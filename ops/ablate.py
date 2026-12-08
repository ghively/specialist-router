"""Do the small helpers add anything over one judge alone? Fits the gate with different member sets on development sources and
measures on held-out sources. Usage: python ops/ablate.py rescored.jsonl labels.jsonl..."""
import json
import sys

sys.path.insert(0, ".")
from specialist_router import check, evidence, fit  # noqa: E402

labels = {r["key"]: r for f in sys.argv[2:] for r in map(json.loads, open(f))}
rows = []
for c in map(json.loads, open(sys.argv[1])):
    claim = {"name": c["name"], "sentence": c["sentence"], "source": c["quote"] or evidence.select(c["sentence"], c["full"])}
    rows.append({"group": c["id"], "field": c["field"], "claim": claim, "scores": c["scores"],
                 "label": labels[c["key"]]["supported"], "useful": labels[c["key"]]["useful"]})
held = [r for r in rows if fit.bucket(r["group"], 10) < 3]


def auc(pairs):
    pos = [p for p, y in pairs if y]
    neg = [p for p, y in pairs if not y]
    return sum((a > b) + 0.5 * (a == b) for a in pos for b in neg) / max(len(pos) * len(neg), 1)


def slice_(pairs, share):
    top = sorted(pairs, reverse=True)[:max(int(len(pairs) * share), 1)]
    return f"{sum(y for _, y in top)}/{len(top)}"


ALL = ["bge_small", "hhem", "lettuce", "tamarillo", "judge", "verifier"]
sets = {"judge alone": ["judge"], "judge + tamarillo": ["judge", "tamarillo"], "judge + verifier": ["judge", "verifier"],
        "all six": ALL}
for m in ALL[:-2] + ["verifier"]:
    sets[f"all but {m}"] = [x for x in ALL if x != m]
print(f"{len(held)} held-out claims, {sum(r['label'] for r in held)} supported")
print(f"{'members':22} ranking  best 20%  best 33%  best 50%   (supported | supported and useful at best 33%)")
for name, members in sets.items():
    w, _ = fit.fit([r for r in rows if fit.bucket(r["group"], 10) >= 3], members)
    p = [(check.probability(w, r["claim"], r["scores"]), r["label"]) for r in held]
    u = [(check.probability(w, r["claim"], r["scores"]), r["label"] and r["useful"]) for r in held]
    print(f"{name:22} {auc(p):.3f}    {slice_(p, .2):8} {slice_(p, .33):8} {slice_(p, .5):8}   | {slice_(u, .33)}")
