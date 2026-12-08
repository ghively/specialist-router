"""What one step hands the next: each receives only the context it needs, and the same evidence everywhere."""
import unittest

from specialist_router import llm, write
from specialist_router.steps import claims

PAGE = ("---\n" + "tag: x\n" * 3000 + "---\n# T\n\n" + "Filler about the weather and nothing else at all.\n\n" * 400
        + "T converts handwritten notes into typed text.\n")


def record(**claim):
    return {"page": PAGE, "claims": [{"name": "T", "field": "how_it_works", "quote": "", "scores": {}, **claim}]}


class Evidence(unittest.TestCase):
    def test_a_written_sentence_is_checked_against_the_passages_it_was_written_from(self):
        r = record(sentence="T reads audio.", quote="T reads audio files.")
        self.assertEqual(claims.asked(r, r["claims"][0])["source"], "T reads audio files.")

    def test_a_held_sentence_gets_the_passages_that_bear_on_it_however_deep_in_the_page(self):
        r = record(sentence="T turns handwritten notes into typed text.")
        source = claims.asked(r, r["claims"][0])["source"]
        self.assertIn("converts handwritten notes", source)
        self.assertNotIn("tag: x", source)
        self.assertLessEqual(len(source), claims.EVIDENCE_CHARS)

    def test_the_judge_reads_that_same_evidence_once(self):
        r, seen = record(sentence="T reads audio.", quote="T reads audio files."), []
        ctx = type("C", (), {"params": {}, "chat": lambda self, role, fn, *a: seen.append(a) or 0.5})()
        claims.judge(r, ctx)
        self.assertEqual(seen[0], ("T", "T reads audio.", "T reads audio files."))


class Sentences(unittest.TestCase):
    def test_the_writer_only_passes_on_whole_sentences_that_name_a_subject(self):
        self.assertTrue(write.whole("T turns notes into typed text."))
        for bad in ("to animate anime characters", "The inbetweening of cartoon line drawings", "T is."):
            self.assertFalse(write.whole(bad), bad)

    def test_the_writer_is_told_the_shape_wanted(self):
        sent, real = {}, llm.post
        llm.post = lambda url, payload, timeout=0: sent.update(payload) or {"choices": [{"finish_reason": "stop", "message": {"content": ""}}]}
        try:
            write.ask("u", "T", "when_to_use", ["a"])
        finally:
            llm.post = real
        self.assertIn("complete sentences", sent["messages"][0]["content"])
        self.assertIn("T", sent["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
