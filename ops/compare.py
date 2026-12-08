"""Old against new ranking power per checker, for all, held-out and newest labelled claims. Usage: python ops/compare.py rescored.jsonl labels.jsonl... """
import hashlib
import json
import sys

rows = [json.loads(x) for x in open(sys.argv[1])]
labels = {r["key"]: r for f in sys.argv[2:] for r in map(json.loads, open(f))}
held = lambda r: int(hashlib.sha1(r["id"].encode()).hexdigest(), 16) % 10 < 3


def auc(sel, key, m):
    pos = [r[key][m] for r in sel if labels[r["key"]]["supported"] and r[key].get(m) is not None]
    neg = [r[key][m] for r in sel if not labels[r["key"]]["supported"] and r[key].get(m) is not None]
    return round(sum((a > b) + 0.5 * (a == b) for a in pos for b in neg) / max(len(pos) * len(neg), 1), 2) if pos and neg else None


for name, sel in (("all", rows), ("held-out sources", [r for r in rows if held(r)])):
    share = sum(labels[r["key"]]["supported"] for r in sel) / len(sel)
    print(f"{name}: {len(sel)} claims, {share:.0%} supported (0.5 = no better than chance)")
    for m in ("bge_small", "hhem", "lettuce", "tamarillo", "judge", "verifier"):
        old = auc(sel, "old_scores", m) if m != "verifier" else "-"
        print(f"   {m:10} old {old}   new {auc(sel, 'scores', m)}")
