"""Fit the release gate: a logistic regression over checker scores and simple features, with a threshold chosen so that the
share of right claims among those released is at least the target with 95% confidence. Claims from one source stay together,
the threshold is chosen on development sources only, and the report is from sources never used for either."""
import hashlib

import numpy as np
from scipy.optimize import minimize
from scipy.stats import beta

from specialist_router import check

FEATURES = ["numbers", "names", "pairs", "length", "advice", "hearsay"]
NEVER = 1.01


def lower_bound(right, total, confidence=0.95):
    """One-sided exact (Clopper-Pearson) lower bound on a proportion."""
    return 0.0 if right == 0 else float(beta.ppf(1 - confidence, right, total - right + 1))


def table(rows, members):
    return np.array([[check.transform("logit", r["scores"][m]) for m in members]
                     + [check.features(r["claim"])[f] for f in FEATURES] for r in rows], dtype=float)


def train(rows, members, penalty=1.0):
    x, y = table(rows, members), np.array([r["label"] for r in rows], dtype=float)
    mean, scale = x.mean(0), x.std(0)
    scale[scale == 0] = 1.0
    z = np.hstack([np.ones((len(x), 1)), (x - mean) / scale])

    def loss(w):
        s = z @ w
        gradient = z.T @ (1 / (1 + np.exp(-s)) - y)
        gradient[1:] += penalty * w[1:]
        return np.sum(np.logaddexp(0, s) - y * s) + penalty / 2 * w[1:] @ w[1:], gradient

    w = minimize(loss, np.zeros(z.shape[1]), jac=True, method="L-BFGS-B").x
    return {"members": {m: "logit" for m in members}, "features": FEATURES, "mean": mean.tolist(), "scale": scale.tolist(),
            "intercept": float(w[0]), "coef": w[1:].tolist(), "high": NEVER}


def bucket(group, parts):
    return int(hashlib.sha1(group.encode()).hexdigest(), 16) % parts


def threshold(probabilities, labels, target):
    """The lowest threshold whose released claims are certified right often enough."""
    best = NEVER
    right = total = 0
    ordered = sorted(zip(probabilities, labels), reverse=True)
    for i, (p, label) in enumerate(ordered):
        right, total = right + label, total + 1
        if (i + 1 == len(ordered) or ordered[i + 1][0] != p) and lower_bound(right, total) >= target:
            best = p
    return float(best)


def measured(weights, rows):
    verdicts = [(check.decide(weights, r["claim"], r["scores"])["verdict"] == "release", r["label"]) for r in rows]
    released = [label for out, label in verdicts if out]
    return {"claims": len(rows), "right": int(sum(r["label"] for r in rows)), "released": len(released),
            "released_right": int(sum(released)), "precision": sum(released) / len(released) if released else None,
            "precision_at_least": lower_bound(int(sum(released)), len(released)) if released else None}


def fit(rows, members, target=0.9, folds=5):
    """rows: {"group", "claim": {name, sentence, source}, "scores", "label"}. Returns (weights, report)."""
    rows = [r for r in rows if all(r["scores"].get(m) is not None for m in members)]
    dev = [r for r in rows if bucket(r["group"], 10) >= 3]
    held = [r for r in rows if bucket(r["group"], 10) < 3]
    probabilities, labels = [], []
    for k in range(folds):
        inside = [r for r in dev if bucket("fold" + r["group"], folds) != k]
        outside = [r for r in dev if bucket("fold" + r["group"], folds) == k]
        if inside and outside:
            weights = train(inside, members)
            for r in outside:
                passes = check.numbers_present(r["claim"]["sentence"], r["claim"]["source"])
                probabilities.append(check.probability(weights, r["claim"], r["scores"]) if passes else 0.0)
                labels.append(int(r["label"]))
    weights = train(dev, members)
    weights["high"] = threshold(probabilities, labels, target)
    report = {"target": target, "threshold": weights["high"], "development": {"claims": len(dev), "right": int(sum(labels))},
              "held_out": measured(weights, held)}
    return weights, report
