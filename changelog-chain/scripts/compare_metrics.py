"""Compare two metrics.json files and print every number that differs (the run time is ignored).

Usage: python scripts/compare_metrics.py results/real-cpu/metrics.json <your-run>/metrics.json
Exit code 0 means the two runs gave the same results.
"""
import json
import sys


def flat(x, p=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from flat(v, f"{p}.{k}" if p else k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from flat(v, f"{p}[{i}]")
    else:
        yield p, x


a, b = (dict(flat(json.load(open(f)))) for f in sys.argv[1:3])
diff = [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if k != "run.when" and a.get(k) != b.get(k)]
for k, x, y in diff:
    print(f"{k}: {x} -> {y}")
print("same results" if not diff else f"{len(diff)} values differ")
sys.exit(1 if diff else 0)
