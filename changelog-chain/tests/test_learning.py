import random

from smchain.generate import read_jsonl
from smchain.learner import KindModel, OnlineConformal


def test_kind_model_learns_online(small_data):
    from smchain.gitsource import build_repo, read_events

    repo = small_data / "repo"
    if not repo.exists():
        build_repo(small_data, repo)
    events = read_events(repo)
    truth = {t["event_id"]: t for t in read_jsonl(small_data / "truth.jsonl")}
    m = KindModel()
    right = []
    for e in events:
        p = m.proba(e)
        right.append(max(p, key=p.get) == truth[e["event_id"]]["kind"])
        m.update(e, truth[e["event_id"]]["kind"])
    first, last = sum(right[:30]) / 30, sum(right[-50:]) / 50
    assert last > 0.85 and last > first


def test_conformal_coverage_is_close_to_promise():
    rng = random.Random(0)
    c = OnlineConformal(alpha=0.1, min_history=30, window=400)
    labels = list("abcde")
    hits = n = 0
    for i in range(3000):
        truth = rng.choice(labels)
        # a noisy model: right answer gets a random boost
        raw = {k: rng.random() + (1.5 * rng.random() if k == truth else 0) for k in labels}
        z = sum(raw.values())
        probs = {k: v / z for k, v in raw.items()}
        if c.ready:
            hits += truth in c.predict_set(probs)
            n += 1
        c.update(probs, truth)
    assert 0.86 <= hits / n <= 0.94


def test_conformal_unsure_before_history():
    c = OnlineConformal(min_history=5)
    assert len(c.predict_set({"a": 0.99, "b": 0.01})) == 2
