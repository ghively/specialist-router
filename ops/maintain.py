"""For the earlier prose pipelines only (it needs weights.json; pipelines/extractive.toml has no self-check).
The self-check, with local models only: damaged copies of released claims go through the checkers again. If the gate lets
them pass, releasing is switched off until it is fitted again. Usage: python ops/maintain.py [--results out/run]"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")
from specialist_router import engine, llm, watch  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--results", default="out/run")
ap.add_argument("--lanes", default="lanes.json")
args = ap.parse_args()
weights_path, log = Path("weights.json"), Path(args.results) / "results.jsonl"
if not weights_path.exists() or not log.exists():
    sys.exit(0)
weights = json.loads(weights_path.read_text())
team = engine.Team(json.loads(Path(args.lanes).read_text()))


def score(claim):
    return {m: team.call(m, lambda url: llm.supported(url, claim["name"], claim["sentence"], claim["source"])) if m == "judge"
            else team.worker(m, claim) for m in weights["members"]}


report = watch.judge_gate(weights, watch.canaries([json.loads(x) for x in log.read_text().splitlines()]), score)
report["when"] = time.strftime("%Y-%m-%d %H:%M")
with open("out/health.jsonl", "a") as f:
    f.write(json.dumps(report) + "\n")
print("self-check", report)
if report["healthy"] is False:
    weights_path.rename("weights.off.json")
    print("releasing switched off: the gate passed too many damaged claims")
