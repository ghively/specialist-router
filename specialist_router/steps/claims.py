"""Steps for any pipeline that has claims to check against a source. A record holds "claims": [{"name", "sentence", "quote", "scores"}];
a claim carries its own "source", or shares the record's "page"."""
import json
from pathlib import Path

from specialist_router import check as gates, useful
from specialist_router import distort, evidence, llm, write

EVIDENCE_CHARS = evidence.CHARS


def from_file(params):
    """JSON lines of {"id", "name", "sentence", "source"}."""
    out = []
    for line in Path(params["path"]).read_text().splitlines():
        r = json.loads(line)
        out.append({"id": str(r["id"]), "claims": [{"name": r["name"], "sentence": r["sentence"], "source": r["source"],
                                                    "quote": r.get("quote", ""), "scores": {}}]})
    return out


def source_of(record, claim):
    """A source given with the claim; else the passages it was written from; else the passages of the page that bear on it."""
    return claim.get("source") or claim.get("quote") or evidence.select(claim["sentence"], record["page"])


def asked(record, claim):
    return {"name": claim["name"], "sentence": claim["sentence"], "source": source_of(record, claim)}


def split(record, ctx):
    """One claim per fact, so a distorted half cannot hide behind a true half. Unsplit if the splitter is not there."""
    out = []
    for c in record.get("claims", []):
        atoms = ctx.worker("split", {"title": c["name"], "text": c["sentence"]}) if ctx.has("split") else None
        out += [{**c, "sentence": a, "scores": {}} for a in atoms or [c["sentence"]]]
    record["claims"] = out


def check(record, ctx):
    """One checker. Point the role "member" at the lane to use; stages with different members run side by side."""
    for c in record.get("claims", []):
        c["scores"][ctx.lane("member")] = ctx.worker("member", asked(record, c))


check.roles = ("member",)


def judge(record, ctx):
    """A chat model's probability of yes."""
    for c in record.get("claims", []):
        c["scores"][ctx.params.get("as", "judge")] = ctx.chat("judge", llm.supported, c["name"], c["sentence"], source_of(record, c))


judge.roles = ("judge",)


def usefulness(record, ctx):
    """For claims copied from the page: is it a good line for its field? The small judge (lane "useful", ops/distill.py) scores
    if it is there, as "small"; otherwise the large one, as "judge". Their scales differ, so the gate has a cut for each.
    A failed call leaves the record for the next pass."""
    for c in record.get("claims", []):
        if ctx.has("useful"):
            by, score = "small", ctx.worker("useful", {k: c[k] for k in ("name", "field", "sentence")})
        else:
            by, score = "judge", ctx.chat("judge", write.useful_score, c["name"], c["field"], c["sentence"])
        if score is None:
            record["retry"] = True
            return
        c["scores"][by] = score


usefulness.roles = ("judge",)


def gate(record, ctx):
    """Release needs fitted weights, the whole committee, a probability over the threshold and no loss of hedging."""
    path = Path(ctx.params.get("weights", "weights.json"))
    weights = json.loads(path.read_text()) if path.exists() else None
    for c in record.get("claims", []):
        claim = asked(record, c)
        if "min_score" in ctx.params:  # a claim copied from its page is supported by construction; only its use is scored
            by, cut = ("small", "min_small") if "small" in c["scores"] else ("judge", "min_score")
            ok = (c["scores"].get(by) or 0) >= ctx.params[cut]
            decision = {"verdict": "release" if ok else "escalate", "p": c["scores"].get(by), "why": "" if ok else "not a useful line"}
        else:
            decision = gates.decide(weights, claim, c["scores"]) if weights else {"verdict": "escalate", "p": None, "why": "gate not fitted"}
        if decision["verdict"] == "release" and not distort.compatible(c["sentence"], c.get("quote", "")):
            decision = {**decision, "verdict": "escalate", "why": "stronger than its source"}
        if decision["verdict"] == "release" and (why := useful.unfit(c["field"], c.get("name", ""), c["sentence"])):
            decision = {**decision, "verdict": "escalate", "why": why}
        c.update(decision)


def subject(record, ctx):
    """A released line in a field with a cut must also be about this project, not a sibling or a dataset on the same page."""
    for c in record.get("claims", []):
        cut = ctx.params["cuts"].get(c["field"])
        if c.get("verdict") != "release" or cut is None:
            continue
        score = ctx.chat("judge", write.subject_score, c["name"], c["sentence"], record["page"])
        if score is None:  # hold the line now and ask again next pass
            record["retry"] = True
        c["scores"]["subject"] = score
        if score is None or score < cut:
            c.update(verdict="escalate", why="may be about something else")


subject.roles = ("judge",)
