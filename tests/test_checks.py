import unittest

from specialist_router import write
from specialist_router.steps import claims


def claim(field="how_it_works", **scores):
    s = "T reads audio files and turns them into text."
    return {"name": "T", "field": field, "sentence": s, "quote": s, "scores": scores}


class Ctx:
    def __init__(self, small=None, subject=None, has_small=True, **params):
        self.small, self.subject, self.has_small, self.params, self.chats = small, subject, has_small, params, []

    def has(self, role):
        return role == "useful" and self.has_small

    def worker(self, role, payload):
        return self.small

    def chat(self, role, fn, *args):
        self.chats.append(fn)
        return self.subject if fn is write.subject_score else 0.99


class SmallJudge(unittest.TestCase):
    def test_the_small_judge_is_used_when_it_has_a_lane(self):
        record, ctx = {"claims": [claim()]}, Ctx(small=0.93)
        claims.usefulness(record, ctx)
        self.assertEqual(record["claims"][0]["scores"], {"small": 0.93})
        self.assertEqual(ctx.chats, [])

    def test_without_its_lane_the_large_judge_scores(self):
        record = {"claims": [claim()]}
        claims.usefulness(record, Ctx(has_small=False))
        self.assertEqual(record["claims"][0]["scores"], {"judge": 0.99})

    def test_each_judge_has_its_own_cut(self):
        record = {"claims": [claim(small=0.93), claim(small=0.9), claim(judge=0.93), claim(small=None)]}
        claims.gate(record, Ctx(min_score=0.95, min_small=0.92))
        self.assertEqual([c["verdict"] for c in record["claims"]], ["release", "escalate", "escalate", "escalate"])


class Subject(unittest.TestCase):
    def run_one(self, field, score):
        c = {**claim(field, small=0.99), "verdict": "release"}
        record, ctx = {"page": c["sentence"], "claims": [c]}, Ctx(subject=score, cuts={"when_to_use": 0.8, "when_not_to_use": 0.5})
        claims.subject(record, ctx)
        return c, ctx

    def test_a_line_about_something_else_is_held(self):
        self.assertEqual(self.run_one("when_to_use", 0.7)[0]["verdict"], "escalate")
        self.assertEqual(self.run_one("when_not_to_use", 0.7)[0]["verdict"], "release")

    def test_no_answer_holds_the_line(self):
        self.assertEqual(self.run_one("when_to_use", None)[0]["verdict"], "escalate")

    def test_fields_without_a_cut_are_not_asked(self):
        c, ctx = self.run_one("how_it_works", 0.0)
        self.assertEqual((c["verdict"], ctx.chats), ("release", []))


if __name__ == "__main__":
    unittest.main()
