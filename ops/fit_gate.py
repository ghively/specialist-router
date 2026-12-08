"""Fit the gate from labelled claims and apply it to everything already processed. Runs on this machine only.
Usage: python ops/fit_gate.py --claims a.jsonl [b.jsonl] --labels a.jsonl [b.jsonl] [--lanes lanes.json] [--results out/run]"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from specialist_router import check, distort, engine, evidence, fit, useful  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--claims", nargs="+", required=True)
ap.add_argument("--labels", nargs="+", required=True)
ap.add_argument("--lanes", default="lanes.json")
ap.add_argument("--results", default="out/run")
ap.add_argument("--members", nargs="+", default=["judge"])
args = ap.parse_args()
team = engine.Team(json.loads(Path(args.lanes).read_text()))
labels = {r["key"]: r for f in args.labels for r in map(json.loads, open(f))}
claims = {r["key"]: r for f in args.claims for r in map(json.loads, open(f))}


def with_verifier(scores, claim):
    if "verifier" in team.lanes and scores.get("verifier") is None:
        scores = {**scores, "verifier": team.worker("verifier", claim)}
    return scores


rows = []
for key, label in labels.items():
    c = claims[key]
    claim = {"name": c["name"], "sentence": c["sentence"], "source": c["quote"] or evidence.select(c["sentence"], c["full"])}
    rows.append({"group": c["id"], "field": c["field"], "claim": claim, "scores": with_verifier(c["scores"], claim),
                 "label": label["supported"], "useful": label["useful"]})
members = args.members
weights, report = fit.fit(rows, members)
held = [r for r in rows if fit.bucket(r["group"], 10) < 3]
out = [r for r in held if check.decide(weights, r["claim"], r["scores"])["verdict"] == "release"
       and not useful.unfit(r["field"], r["claim"]["name"], r["claim"]["sentence"])]
report["held_out_after_rules"] = {"released": len(out), "supported": sum(r["label"] for r in out),
                                  "supported_and_useful": sum(r["label"] and r["useful"] for r in out)}
Path("weights.json").write_text(json.dumps(weights))
Path("out/gate-report.json").write_text(json.dumps(report, indent=1))
print(json.dumps(report))
log = Path(args.results) / "results.jsonl"
if weights["high"] <= 1 and log.exists():
    released = []
    for record in map(json.loads, log.read_text().splitlines()):
        for c in record.get("claims", []):
            if not c.get("quote"):  # held guides are checked against their page, read again from the cache
                continue
            claim = {"name": c["name"], "sentence": c["sentence"], "source": c["quote"]}
            if (check.decide(weights, claim, with_verifier(c["scores"], claim))["verdict"] == "release"
                    and distort.compatible(c["sentence"], c["quote"]) and not useful.unfit(c["field"], c["name"], c["sentence"])):
                released.append({"id": record["id"], "field": c["field"], "sentence": c["sentence"], "quote": c["quote"]})
    (Path(args.results) / "released.jsonl").write_text("".join(json.dumps(r) + "\n" for r in released))
    print(len(released), "claims released from past results")
