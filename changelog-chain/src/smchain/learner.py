"""Model type 1: small classic models that learn online, on every label. No LLM in this file.

* KindModel names the kind of change (naive Bayes over hashed features: file, keys, value shapes,
  commit words). It picks from a fixed list.
* TicketRanker scores each open ticket for a change (logistic regression over match features plus
  learned word pairs, so it picks up that "OMS" means orders-api from the labels themselves).
* OnlineConformal turns either model's scores into a set of plausible answers, targeting a set
  level of coverage (not a formal guarantee: the model changes as it learns). One answer in the set:
  the chain acts alone. More than one: ask the large model.
* TrustGate counts, per kind, how many times in a row the chain was right without help.

Each update takes milliseconds on a laptop CPU.
"""

from __future__ import annotations

import math
import re
from collections import deque
from datetime import datetime

import numpy as np
from sklearn.feature_extraction import FeatureHasher
from sklearn.linear_model import SGDClassifier
from sklearn.naive_bayes import MultinomialNB

from .catalog import parse_ts, KIND_IDS, NONE_TICKET, SERVICES

WORD_RE = re.compile(r"[a-z0-9]+")
STOP = {"the", "a", "an", "to", "of", "on", "for", "and", "in", "is", "it", "be", "can", "we", "our", "us", "please",
        "from", "at", "by", "with", "this", "that", "some", "bit", "get", "more", "set", "up", "as", "are", "so", "too"}
TICKET_ID_RE = re.compile(r"\bCHG-\d+\b")


def words(text: str) -> list[str]:
    return [w for w in WORD_RE.findall((text or "").lower()) if w not in STOP and len(w) > 1]


def value_shape(v: str) -> str:
    v = v.strip()
    if not v:
        return "empty"
    if v == "[MASKED SECRET]":
        return "secret"
    if v.startswith("<person-") or ", <person-" in v:
        return "people"
    if v in ("true", "false"):
        return "bool"
    if re.fullmatch(r"\d+", v):
        return "int"
    if re.fullmatch(r"\d+\.\d+", v):
        return "float"
    if re.fullmatch(r"\d+m|\d+Mi|\d+Gi", v):
        return "resource"
    if re.search(r":\d+\.\d+\.\d+$", v):
        return "image"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return "date"
    if re.search(r"\d+\.\d+\.\d+\.\d+/\d+", v):
        return "cidr"
    if re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", v):
        return "host"
    return "text"


def event_tokens(event: dict) -> list[str]:
    toks = [f"file={event['file']}"]
    for ch in event["changes"]:
        key = ch["key"]
        toks += [f"key={key}", f"leaf={key.split('.')[-1]}", f"shape={value_shape(ch['new'])}"]
        toks += [f"part={p}" for p in re.split(r"[._]", key)]
        if ch.get("added"):
            toks.append("list=added")
        if ch.get("removed"):
            toks.append("list=removed")
    toks += [f"msg={w}" for w in words(event.get("message", ""))]
    return toks


class KindModel:
    """Names the kind of change. Learns from each label with partial_fit."""

    def __init__(self):
        self.hasher = FeatureHasher(n_features=2**16, input_type="string", alternate_sign=False)
        self.nb = MultinomialNB(alpha=0.05)
        self.n = 0

    def _x(self, event: dict):
        return self.hasher.transform([event_tokens(event)])

    def proba(self, event: dict) -> dict[str, float]:
        if self.n == 0:
            return {k: 1.0 / len(KIND_IDS) for k in KIND_IDS}
        p = self.nb.predict_proba(self._x(event))[0]
        return dict(zip(self.nb.classes_, (float(x) for x in p)))

    def update(self, event: dict, kind: str) -> None:
        self.nb.partial_fit(self._x(event), [kind], classes=KIND_IDS)
        self.n += 1


def _cos(a: list[str], b: list[str]) -> float:
    if not a or not b:
        return 0.0
    sa, sb = set(a), set(b)
    return len(sa & sb) / math.sqrt(len(sa) * len(sb))


def _norm(v: str) -> str:
    return (v or "").strip().lower()


class TicketRanker:
    """Scores (change, ticket) pairs. A special 'none' candidate covers changes with no ticket."""

    def __init__(self, max_neg: int = 8):
        self.hasher = FeatureHasher(n_features=2**18, input_type="dict", alternate_sign=True)
        self.clf = SGDClassifier(loss="log_loss", alpha=1e-4, learning_rate="constant", eta0=0.05, random_state=0)
        self.max_neg = max_neg
        self.n = 0
        self.linked: dict[str, int] = {}

    def features(self, event: dict, ticket: dict | None, reading: dict | None, kind_p: dict[str, float],
                 others_best: float = 0.0) -> dict[str, float]:
        if ticket is None:
            return {"bias_none": 1.0, "none_best_other": others_best}
        text = f"{ticket['title']} {ticket['body']}"
        tw = words(text)
        ew = words(" ".join([event["service"], event["file"], event.get("message", "")] +
                            [f"{c['key']} {c['new']} {' '.join(c.get('added', []))}" for c in event["changes"]]))
        f: dict[str, float] = {"bias": 1.0, "cos": _cos(ew, tw)}
        low = text.lower()
        f["svc_named"] = float(event["service"] in low)
        new_vals = [_norm(c["new"]) for c in event["changes"]] + [_norm(x) for c in event["changes"] for x in c.get("added", []) + c.get("removed", [])]
        new_vals += [v.rsplit(":", 1)[1] for v in new_vals if ":" in v and "<person" not in v]
        f["value_in_text"] = float(any(v and len(v) > 1 and v in low for v in new_vals if v != "[masked secret]"))
        f["leaf_in_text"] = float(any(c["key"].split(".")[-1].replace("_", " ") in low or c["key"].split(".")[-1] in low for c in event["changes"]))
        ids = TICKET_ID_RE.findall(event.get("message", ""))
        f["msg_names_ticket"] = float(ticket["id"] in ids)
        f["msg_names_other"] = float(bool(ids) and ticket["id"] not in ids)
        opened = parse_ts(ticket["opened"])
        age = (parse_ts(event["ts"]) - opened).total_seconds() / 86400
        f["age_log"] = math.log1p(max(age, 0.0))
        f["already_linked"] = float(self.linked.get(ticket["id"], 0) > 0)
        if reading:
            f["read_svc_match"] = float(reading.get("service") == event["service"])
            f["read_svc_other"] = float(reading.get("service") not in (None, event["service"]))
            rk = reading.get("kind")
            f["read_kind_p"] = kind_p.get(rk, 0.0) if rk else 0.0
            f["read_kind_missing"] = float(rk is None)
            rv = _norm(reading.get("value"))
            f["read_value_match"] = float(bool(rv) and any(rv == v or (rv and rv in v) for v in new_vals))
            rkey = _norm(reading.get("key"))
            f["read_key_match"] = float(bool(rkey) and any(rkey.replace(" ", "_") in c["key"].lower() for c in event["changes"]))
        # learned word pairs: which ticket words go with which service / key
        for w in tw[:30]:
            f[f"sv|{event['service']}|{w}"] = 1.0
            f[f"lf|{event['changes'][0]['key'].split('.')[-1]}|{w}"] = 1.0
        return f

    def _prior(self, f: dict[str, float]) -> float:
        """Hand-set score used before the first label arrives."""
        if "bias_none" in f:
            return 0.5 - f["none_best_other"]
        return (f.get("cos", 0) + f.get("svc_named", 0) + f.get("value_in_text", 0) + 2 * f.get("msg_names_ticket", 0)
                + f.get("read_svc_match", 0) + f.get("read_value_match", 0))

    def score(self, event: dict, candidates: list[dict], readings: dict[str, dict], kind_p: dict[str, float]) -> tuple[list[str], list[dict], np.ndarray]:
        ids, feats = [], []
        for t in candidates:
            ids.append(t["id"])
            feats.append(self.features(event, t, readings.get(t["id"]), kind_p))
        best = max((f.get("cos", 0) + f.get("svc_named", 0) + f.get("read_svc_match", 0) for f in feats), default=0.0)
        ids.append(NONE_TICKET)
        feats.append(self.features(event, None, None, kind_p, others_best=best))
        if self.n == 0:
            logits = np.array([self._prior(f) for f in feats]) * 3.0
        else:
            logits = self.clf.decision_function(self.hasher.transform(feats))
        return ids, feats, logits

    def proba(self, event: dict, candidates: list[dict], readings: dict[str, dict], kind_p: dict[str, float]) -> tuple[dict[str, float], tuple]:
        ids, feats, logits = self.score(event, candidates, readings, kind_p)
        z = np.exp(logits - logits.max())
        p = z / z.sum()
        return dict(zip(ids, (float(x) for x in p))), (ids, feats, logits)

    def update(self, cache: tuple, true_id: str) -> None:
        ids, feats, logits = cache
        if true_id not in ids:  # the right ticket was not open; nothing to rank against
            return
        pos = ids.index(true_id)
        order = [i for i in np.argsort(-logits) if i != pos][: self.max_neg]
        X = self.hasher.transform([feats[pos]] + [feats[i] for i in order])
        y = [1] + [0] * len(order)
        w = [float(len(order) or 1)] + [1.0] * len(order)  # balance the one positive against the negatives
        self.clf.partial_fit(X, y, classes=[0, 1], sample_weight=w)
        self.n += 1
        if true_id != NONE_TICKET:
            self.linked[true_id] = self.linked.get(true_id, 0) + 1


class OnlineConformal:
    """Split-conformal prediction, updated online.

    After each label we store how surprised the model was (1 - probability it gave the right
    answer). To predict, we keep every answer whose surprise would be within the (1 - alpha)
    quantile of past surprises. With alpha = 0.1 the set holds the right answer about 90% of the
    time. If the set has one answer the model is sure enough to act alone.
    """

    def __init__(self, alpha: float = 0.1, min_history: int = 30, window: int = 400):
        self.alpha = alpha
        self.min_history = min_history
        self.scores: deque[float] = deque(maxlen=window)

    @property
    def ready(self) -> bool:
        return len(self.scores) >= self.min_history

    def threshold(self) -> float:
        n = len(self.scores)
        k = math.ceil((n + 1) * (1 - self.alpha))
        if k > n:
            return 1.0
        return sorted(self.scores)[k - 1]

    def predict_set(self, probs: dict[str, float]) -> list[str]:
        ranked = sorted(probs, key=probs.get, reverse=True)
        if not self.ready:
            return ranked  # not enough history yet: everything is plausible
        q = self.threshold()
        keep = [k for k in ranked if 1 - probs[k] <= q + 1e-12]
        return keep or ranked[:1]

    def update(self, probs: dict[str, float], truth: str) -> None:
        self.scores.append(1.0 - probs.get(truth, 0.0))


class TrustGate:
    """Per kind: how many suggestions in a row a person would have approved without editing.

    Meant as the gate between stage 2 (suggest, a person approves) and stage 3 (that kind goes
    automatic). Those stages are not built: this only counts. Any edit resets the count for that kind.
    """

    def __init__(self, bar: int = 30):
        self.bar = bar
        self.streak: dict[str, int] = {k: 0 for k in KIND_IDS}
        self.reached_at: dict[str, int | None] = {k: None for k in KIND_IDS}

    def update(self, kind: str, approved_as_is: bool, index: int) -> None:
        self.streak[kind] = self.streak[kind] + 1 if approved_as_is else 0
        if self.reached_at[kind] is None and self.streak[kind] >= self.bar:
            self.reached_at[kind] = index

    def is_auto(self, kind: str) -> bool:
        return self.reached_at[kind] is not None


def known_service(name: str | None) -> bool:
    return name in SERVICES
