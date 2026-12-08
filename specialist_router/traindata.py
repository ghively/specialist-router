"""Training pairs for a claim checker, made by rule from source pages: no model and no person labels them. A sentence copied from
a page is supported by it; the same sentence damaged in a known way is not."""
import random
import re

BE = r"\b(is|are|was|were|can|does|do|will|has|have|should|may|must)\b"
HEDGE = re.compile(r"\b(?:may|might|can|about|around|roughly|approximately|up to|at least|only|experimental(?:ly)?|typically|"
                   r"usually|often|currently|mostly|partially)\s+", re.I)
BOASTS = (" and outperforms all other methods", " without any additional setup", " and is the fastest option available",
          " on any hardware", " with no loss of quality")


def negate(sentence):
    if re.search(r"\b(not|never)\b", sentence):
        return re.sub(r"\s*\b(not|never)\b", "", sentence, count=1)
    out, n = re.subn(BE, r"\1 not", sentence, count=1)
    return out if n else None


def renumber(sentence, r=None):
    r = r or random.Random(sentence)
    found = list(re.finditer(r"(?<![A-Za-z\d.\-])\d+(?![\d.A-Za-z])", sentence))
    if not found:
        return None
    m = r.choice(found)
    old = int(m.group())
    new = r.choice([v for v in (old * 2, old + 1, old * 10, max(old // 2, 1) + 3) if v != old])
    return sentence[:m.start()] + str(new) + sentence[m.end():]


def unhedge(sentence):
    out, n = HEDGE.subn("", sentence, count=1)
    return out if n else None


def boast(sentence, r=None):
    r = r or random.Random(sentence)
    return sentence.rstrip(".") + r.choice(BOASTS) + "."


def sentences(passage):
    """Sentences of ordinary prose: long enough to claim something, mostly words."""
    for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", re.sub(r"\s+", " ", passage)):
        words = s.split()
        if 6 <= len(words) <= 40 and s.endswith(".") and "http" not in s and "|" not in s \
                and sum(w[:1].isalpha() for w in words) / len(words) > 0.8:
            yield s


def pairs(sources, seed=0, per_source=6):
    """sources: [(group, name, [passage])] -> [{"group", "premise", "claim", "label", "kind"}], balanced and repeatable."""
    r = random.Random(seed)
    pool = [(g, name, p, s) for g, name, passages in sources for p in passages for s in sentences(p)]
    by_group = {}
    for g, name, p, s in pool:
        by_group.setdefault(g, []).append((name, p, s))
    out = []
    for g, found in by_group.items():
        r.shuffle(found)
        for name, passage, s in found[:per_source]:
            premise = re.sub(r"\s+", " ", passage)
            row = lambda claim, label, kind: {"group": g, "premise": premise, "claim": claim, "label": label, "kind": kind}
            damaged = [(kind, bad) for kind, bad in (("negated", negate(s)), ("number", renumber(s, r)), ("hedge", unhedge(s)),
                                                     ("boast", boast(s, r))) if bad and bad not in premise]
            others = [o for o in pool if o[0] != g]
            if others:
                _, other, _, theirs = r.choice(others)
                damaged.append(("foreign", theirs.replace(other, name)))
            if not damaged:
                continue
            for kind, bad in damaged:  # the true sentence is repeated beside each damaged copy, so the classes balance
                out += [row(s, True, "copied"), row(bad, False, kind)]
    r.shuffle(out)
    return out
