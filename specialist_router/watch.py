"""The chain checks itself with no outside help: claims it released are damaged in known ways and sent through the checkers
again. The gate has to reject the damaged copies. If it stops doing so, releasing is switched off."""
from specialist_router import check, traindata

KINDS = (traindata.negate, traindata.renumber, traindata.unhedge, traindata.boast)


def canaries(records, limit=200):
    out = []
    for record in records:
        for c in record.get("claims", []):
            if c.get("verdict") != "release" or not c.get("quote"):
                continue
            for damage in KINDS:
                bad = damage(c["sentence"])
                if bad and bad not in c["quote"]:
                    out.append({"claim": {"name": c["name"], "sentence": bad, "source": c["quote"]}, "kind": damage.__name__})
    return out[-limit:]


def judge_gate(weights, cases, score, floor=0.9, enough=30):
    """score(claim) -> {member: score}. healthy is None when there is too little to go on."""
    if len(cases) < enough:
        return {"cases": len(cases), "healthy": None}
    passed = {}
    for case in cases:
        verdict = check.decide(weights, case["claim"], score(case["claim"]))["verdict"]
        passed.setdefault(case["kind"], []).append(verdict != "release")
    caught = sum(map(sum, passed.values())) / len(cases)
    return {"cases": len(cases), "caught": round(caught, 3), "by_kind": {k: round(sum(v) / len(v), 3) for k, v in passed.items()},
            "healthy": caught >= floor}
