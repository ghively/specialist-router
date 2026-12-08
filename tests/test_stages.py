import unittest

from specialist_router import check, community, distort, facts, write


class Facts(unittest.TestCase):
    PAGE = "Released under the Apache 2.0 license. The model has 1.5B parameters."

    def test_two_extractors_must_agree_and_the_value_must_be_in_the_page(self):
        self.assertEqual(facts.agree("Apache 2.0", "apache-2.0", self.PAGE), "Apache 2.0")
        self.assertIsNone(facts.agree("Apache 2.0", "MIT", self.PAGE))
        self.assertIsNone(facts.agree("7B", "7B", self.PAGE))

    def test_memory_need_is_worked_out_from_size(self):
        self.assertEqual(facts.billions("1.5B"), 1.5)
        self.assertEqual(facts.billions("340M"), 0.34)
        self.assertAlmostEqual(facts.footprint(4.0), 2.9)
        self.assertIsNone(facts.billions("n/a"))


class Distortion(unittest.TestCase):
    def test_a_wish_must_not_become_praise(self):
        self.assertFalse(distort.compatible("Users praise the streaming support.", "It would be great if it had streaming support."))

    def test_hedges_and_negations_must_survive(self):
        self.assertFalse(distort.compatible("It is faster than Whisper.", "It might be faster than Whisper."))
        self.assertFalse(distort.compatible("It runs on a phone.", "It does not run on a phone."))
        self.assertTrue(distort.compatible("It may be faster than Whisper.", "It might be faster than Whisper."))
        self.assertTrue(distort.compatible("It runs on a phone.", "It runs on a phone."))


class Community(unittest.TestCase):
    def test_only_comments_naming_the_project_count(self):
        got = community.named("whisper.cpp", [{"text": "I use whisper.cpp daily", "url": "u"}, {"text": "nice weather", "url": "v"}])
        self.assertEqual([g["url"] for g in got], ["u"])

    def test_quotes_are_diverse_not_repeated(self):
        items = [{"text": "fast on cpu", "score": .9}, {"text": "fast on cpu!", "score": .8}, {"text": "crashes on long audio", "score": .5}]
        self.assertEqual([q["text"] for q in community.pick(items, 2)], ["fast on cpu", "crashes on long audio"])


class Writing(unittest.TestCase):
    def test_an_answer_without_a_cited_source_is_dropped(self):
        self.assertIsNone(write.accept({"status": "ANSWERABLE", "sources": [], "full_answer": "x"}, 2))
        self.assertIsNone(write.accept({"status": "UNANSWERABLE", "sources": [1], "full_answer": "x"}, 2))
        self.assertIsNone(write.accept({"status": "ANSWERABLE", "sources": [9], "full_answer": "x"}, 2))
        self.assertEqual(write.accept({"status": "ANSWERABLE", "sources": [2], "full_answer": "It reads."}, 2), ("It reads.", [2]))

    def test_advice_follows_from_facts_only(self):
        got = write.advice({"footprint_gb": 0.5, "runs_on": ["cpu"], "licence": "CC-BY-NC-4.0"})
        self.assertTrue(any("without a graphics card" in a for a in got["when_to_use"]))
        self.assertTrue(any("commercial" in a for a in got["when_not_to_use"]))
        self.assertEqual(write.advice({}), {"when_to_use": [], "when_not_to_use": []})


class Gate(unittest.TestCase):
    def test_a_number_missing_from_the_source_fails_at_once(self):
        self.assertFalse(check.numbers_present("It supports 99 languages.", "supports 12 languages"))
        self.assertTrue(check.numbers_present("It supports 12 languages.", "supports 12 languages"))

    def test_the_gate_releases_only_above_the_threshold_with_every_member(self):
        w = {"members": {"a": "raw"}, "features": ["numbers"], "mean": [0, 0], "scale": [1, 1], "coef": [4, 0], "intercept": -2, "high": 0.8}
        claim = {"name": "T", "sentence": "x", "source": "x"}
        self.assertEqual(check.decide(w, claim, {"a": 0.99})["verdict"], "release")
        self.assertEqual(check.decide(w, claim, {"a": 0.2})["verdict"], "escalate")
        self.assertEqual(check.decide(w, claim, {})["verdict"], "escalate")


if __name__ == "__main__":
    unittest.main()
