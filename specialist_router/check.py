"""Stages 10 and 11: free gates, a committee, a judge, and a threshold that decides release or the paid queue."""
import math
import re


def numbers(text):
    return set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)))


def numbers_present(sentence, source):
    return numbers(sentence) <= numbers(source)


def features(claim):
    sentence, source = claim["sentence"], claim["source"].lower()
    numbers = re.findall(r"\d+(?:\.\d+)?", sentence)
    names = re.findall(r"\b[A-Z][A-Za-z0-9\-]{2,}\b", sentence)[1:]
    words = re.findall(r"[a-z0-9]{3,}", sentence.lower())
    pairs = list(zip(words, words[1:]))
    flat = " ".join(re.findall(r"[a-z0-9]{3,}", source))
    share = lambda found, empty: sum(found) / len(found) if found else empty
    return {"numbers": share([n in source for n in numbers], 1.0), "names": share([n.lower() in source for n in names], 1.0),
            "pairs": share([f"{a} {b}" in flat for a, b in pairs], 0.0), "length": float(len(words)),
            "advice": float(bool(re.search(r"\b(avoid|choose|use it|when)\b", sentence, re.I))),
            "hearsay": float(bool(re.search(r"comment|users|people|report", sentence, re.I)))}


def transform(kind, value):
    if kind == "raw":
        return value
    value = min(max(value, 1e-5), 1 - 1e-5)
    return math.log(value / (1 - value))


def probability(weights, claim, scores):
    feats = features(claim)
    row = [transform(kind, scores[m]) for m, kind in weights["members"].items()] + [feats[f] for f in weights["features"]]
    z = weights["intercept"] + sum(c * (x - m) / s for x, m, s, c in zip(row, weights["mean"], weights["scale"], weights["coef"]))
    return 1 / (1 + math.exp(-z))


def decide(weights, claim, scores):
    """Release only with the whole committee present and above the threshold. Everything else goes to the paid queue."""
    missing = [m for m in weights["members"] if scores.get(m) is None]
    if missing:
        return {"verdict": "escalate", "p": None, "why": "missing " + ",".join(missing)}
    if not numbers_present(claim["sentence"], claim["source"]):
        return {"verdict": "escalate", "p": None, "why": "a number is not in the source"}
    p = probability(weights, claim, scores)
    return {"verdict": "release" if p >= weights["high"] else "escalate", "p": round(p, 3), "why": ""}
