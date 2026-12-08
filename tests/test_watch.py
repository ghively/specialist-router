import unittest

from specialist_router import watch

WEIGHTS = {"members": {"m": "raw"}, "features": [], "mean": [0], "scale": [1], "intercept": -5, "coef": [10], "high": 0.9}


def released(n):
    return [{"claims": [{"name": "T", "sentence": f"T may read {i + 20} kinds of file.", "quote": f"T may read {i + 20} kinds of file.",
                         "verdict": "release", "scores": {"m": 1.0}} for i in range(n)]}]


class Canaries(unittest.TestCase):
    def test_released_claims_are_damaged_and_must_be_rejected(self):
        cases = watch.canaries(released(5))
        self.assertTrue(cases and all(c["claim"]["sentence"] != c["claim"]["source"] for c in cases))
        # a checker that notices damage keeps the gate open; one that accepts everything closes it
        sharp = watch.judge_gate(WEIGHTS, cases * 20, lambda claim: {"m": 0.0})
        blind = watch.judge_gate(WEIGHTS, cases * 20, lambda claim: {"m": 1.0})
        self.assertEqual((sharp["healthy"], blind["healthy"]), (True, False))

    def test_too_few_cases_decide_nothing(self):
        self.assertIsNone(watch.judge_gate(WEIGHTS, [], lambda claim: {})["healthy"])


if __name__ == "__main__":
    unittest.main()
