"""Try a chat model as the judge on the labelled claims: ranking power overall and on held-out sources, and how long it takes.
Usage: python ops/judge_test.py <server url> rescored.jsonl labels.jsonl... [--out scores.jsonl]"""
import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, ".")
from specialist_router import llm  # noqa: E402
from specialist_router.steps import claims as steps  # noqa: E402

url, scored, *label_files = sys.argv[1:]
if "--chars" in label_files:  # try shorter evidence
    i = label_files.index("--chars")
    from specialist_router import evidence  # noqa: E402
    evidence.select.__defaults__ = (int(label_files[i + 1]),)
    label_files = label_files[:i] + label_files[i + 2:]
out = None
if "--out" in label_files:
    i = label_files.index("--out")
    out, label_files = label_files[i + 1], label_files[:i]
labels = {r["key"]: r for f in label_files for r in map(json.loads, open(f))}
rows = [json.loads(x) for x in open(scored)]


def ask(r):
    source = steps.source_of({"page": r["full"] or r["quote"]}, {"sentence": r["sentence"], "quote": r["quote"]})
    try:
        return llm.supported(url, r["name"], r["sentence"], source)
    except Exception:
        return None


start = time.time()
with ThreadPoolExecutor(2) as pool:
    results = list(pool.map(ask, rows))
seconds = time.time() - start
if out:
    open(out, "w").write("".join(json.dumps({"key": r["key"], "score": s}) + "\n" for r, s in zip(rows, results)))


def auc(sel):
    pos = [s for r, s in sel if labels[r["key"]]["supported"] and s is not None]
    neg = [s for r, s in sel if not labels[r["key"]]["supported"] and s is not None]
    return round(sum((a > b) + 0.5 * (a == b) for a in pos for b in neg) / max(len(pos) * len(neg), 1), 3)


pairs = list(zip(rows, results))
held = [p for p in pairs if int(hashlib.sha1(p[0]["id"].encode()).hexdigest(), 16) % 10 < 3]
print(f"ranking power all {auc(pairs)}  held-out {auc(held)}  | {seconds / len(rows):.2f} s a claim, {sum(s is None for s in results)} failed")
