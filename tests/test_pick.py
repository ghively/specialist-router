import unittest

from specialist_router import llm, write

PAGE = """---
license: mit
---
# T
![badge](x.png)
T is a speech model that turns audio into text. It runs on a laptop without a GPU.
```python
print("hello there my friend how are you")
```
| a | b |
- Does not support streaming audio input at this time.
- See [the docs](http://x.y) for more.
Short one.
"""


class Pick(unittest.TestCase):
    def test_candidates_are_whole_prose_sentences_only(self):
        got = write.candidates(PAGE)
        self.assertIn("T is a speech model that turns audio into text.", got)
        self.assertIn("It runs on a laptop without a GPU.", got)
        self.assertIn("Does not support streaming audio input at this time.", got)
        self.assertFalse([s for s in got if "print" in s or "|" in s or "http" in s or s == "Short one."])

    def reply(self, content):
        real = llm.post
        llm.post = lambda url, payload, timeout=0: {"choices": [{"finish_reason": "stop", "message": {"content": content}}]}
        try:
            return write.pick("u", "T", ["A one two three four five six.", "B one two three four five six.", "C one two three four five six."])
        finally:
            llm.post = real

    def test_the_text_comes_from_the_page_by_number_never_from_the_model(self):
        got = self.reply('{"how_it_works": [1], "when_to_use": [3, 2], "when_not_to_use": []}')
        self.assertEqual(got, {"how_it_works": ["A one two three four five six."],
                               "when_to_use": ["C one two three four five six.", "B one two three four five six."]})

    def test_bad_numbers_and_prose_are_dropped(self):
        self.assertEqual(self.reply('{"how_it_works": [9, "x", 2, 2]}'), {"how_it_works": ["B one two three four five six."]})
        self.assertEqual(self.reply("I could not do that"), {})


class Steps(unittest.TestCase):
    def test_picked_sentences_become_claims_quoting_themselves_and_are_scored_for_use(self):
        from specialist_router.steps import claims, encyclopedia
        page = "T is a speech model that turns audio into text. It runs on a laptop without a GPU."
        record = {"name": "T", "page": page}

        class Ctx:
            def has(self, role):
                return False

            def chat(self, role, fn, *args):
                if fn is write.pick:
                    return {"how_it_works": [args[1][0]]}
                return 0.9

        encyclopedia.pick_claims(record, Ctx())
        self.assertEqual(record["claims"], [{"name": "T", "field": "how_it_works", "sentence": "T is a speech model that turns audio into text.",
                                             "quote": "T is a speech model that turns audio into text.", "scores": {}}])
        claims.usefulness(record, Ctx())
        self.assertEqual(record["claims"][0]["scores"], {"judge": 0.9})

    def test_use_score_is_the_probability_of_yes(self):
        real = llm.post
        top = [{"token": "yes", "logprob": -0.1}, {"token": "no", "logprob": -2.4}]
        llm.post = lambda url, payload, timeout=0: {"choices": [{"logprobs": {"content": [{"top_logprobs": top}]}}]}
        try:
            self.assertAlmostEqual(write.useful_score("u", "T", "how_it_works", "T reads many kinds of audio files."), 0.9, 1)
        finally:
            llm.post = real


class Gate(unittest.TestCase):
    def test_copied_claims_release_on_use_score_alone(self):
        from specialist_router.steps import claims

        class Ctx:
            params = {"min_score": 0.9}

        record = {"claims": [{"name": "T", "field": "how_it_works", "sentence": "T reads audio files into text.", "quote": "T reads audio files into text.",
                              "scores": {"judge": s}} for s in (0.95, 0.5)]}
        claims.gate(record, Ctx())
        self.assertEqual([c["verdict"] for c in record["claims"]], ["release", "escalate"])


class Network(unittest.TestCase):
    def test_ipv4_addresses_are_tried_before_ipv6(self):
        import socket

        from specialist_router import fetch
        real = fetch._resolve
        fetch._resolve = lambda *a, **k: [(socket.AF_INET6, 1, 6, "", ("::1", 443, 0, 0)), (socket.AF_INET, 1, 6, "", ("1.2.3.4", 443))]
        try:
            self.assertEqual(fetch._ipv4_first("h", 443)[0][0], socket.AF_INET)
        finally:
            fetch._resolve = real
