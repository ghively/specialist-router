import random
import unittest

from specialist_router import check, fit


def rows(n, telling):
    r = random.Random(1)
    out = []
    for i in range(n):
        good = r.random() < 0.6
        base = (0.85 if good else 0.15) if telling else 0.5
        scores = {m: min(max(base + r.uniform(-0.1, 0.1), 0.01), 0.99) for m in ("a", "b")}
        out.append({"group": f"e{i % 60}", "claim": {"name": "T", "sentence": "T reads audio", "source": "T reads audio"},
                    "scores": scores, "label": good})
    return out


class Fit(unittest.TestCase):
    def test_telling_scores_give_a_gate_that_releases_the_good_claims(self):
        weights, report = fit.fit(rows(600, True), ["a", "b"])
        good = check.decide(weights, rows(1, True)[0]["claim"], {"a": 0.9, "b": 0.9})
        bad = check.decide(weights, rows(1, True)[0]["claim"], {"a": 0.1, "b": 0.1})
        self.assertEqual((good["verdict"], bad["verdict"]), ("release", "escalate"))
        self.assertGreaterEqual(report["held_out"]["precision"], 0.9)

    def test_scores_that_say_nothing_release_nothing(self):
        weights, report = fit.fit(rows(600, False), ["a", "b"])
        self.assertEqual(report["held_out"]["released"], 0)
        self.assertEqual(check.decide(weights, rows(1, False)[0]["claim"], {"a": 0.5, "b": 0.5})["verdict"], "escalate")

    def test_a_handful_of_right_answers_is_not_enough_to_certify(self):
        self.assertLess(fit.lower_bound(20, 20), 0.9)
        self.assertGreater(fit.lower_bound(40, 40), 0.9)


if __name__ == "__main__":
    unittest.main()
