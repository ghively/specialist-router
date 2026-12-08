import tempfile
import tomllib
import unittest
from pathlib import Path

from specialist_router import engine
from specialist_router.steps import claims, encyclopedia

ROOT = Path(__file__).resolve().parent.parent
ROLES = ("nuextract", "extractor", "rerank", "tag", "screen", "writer", "judge", "split", "bge_small", "hhem", "lettuce", "tamarillo")
DOWN = {r: "http://127.0.0.1:9" for r in ROLES}
PAGE = "# T\n\n## Overview\n\n" + "T reads audio and writes text for people who need transcripts. " * 12


def ctx(lanes=DOWN, **params):
    return engine.Context(engine.Team(lanes), {"with": params})


class Pipelines(unittest.TestCase):
    def test_every_committed_pipeline_is_valid_against_the_example_lanes(self):
        import json
        lanes = {**json.loads((ROOT / "lanes.earlier.example.json").read_text()), **json.loads((ROOT / "lanes.example.json").read_text())}
        files = sorted((ROOT / "pipelines").glob("*.toml"))
        self.assertGreaterEqual(len(files), 2)
        for f in files:
            engine.build(tomllib.loads(f.read_text()), lanes)


class Claims(unittest.TestCase):
    def test_without_fitted_weights_nothing_is_released(self):
        record = {"claims": [{"name": "T", "sentence": "It reads audio.", "source": "It reads audio.", "quote": "", "scores": {}}]}
        claims.gate(record, ctx(weights="/nonexistent"))
        self.assertEqual(record["claims"][0]["verdict"], "escalate")

    def test_a_sentence_stronger_than_its_quote_is_not_released(self):
        import json
        w = {"members": {"a": "raw"}, "features": ["numbers"], "mean": [0, 0], "scale": [1, 1], "coef": [9, 0], "intercept": 0, "high": 0.5}
        record = {"claims": [{"name": "T", "sentence": "It is fast.", "source": "x", "quote": "It might be fast.", "scores": {"a": 1}}]}
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump(w, f)
            f.flush()
            claims.gate(record, ctx(weights=f.name))
        self.assertEqual((record["claims"][0]["verdict"], record["claims"][0]["why"]), ("escalate", "stronger than its source"))


class Guides(unittest.TestCase):
    def test_a_held_guide_gives_claims_from_its_prose_but_not_from_quoted_fields(self):
        record = {"id": "c/t", "name": "T", "page": PAGE, "passages": [PAGE],
                  "held": {"how_it_works": "It reads audio. It writes text for you.", "people_say": "Users like it.", "install": "pip x"}}
        encyclopedia.held_claims(record, ctx())
        self.assertEqual([c["sentence"] for c in record["claims"]], ["It reads audio.", "It writes text for you."])

    def test_sentences_from_the_writer_keep_their_quote(self):
        record = {"id": "c/t", "name": "T", "page": PAGE, "written": {"how_it_works": {"text": "It reads audio and writes text.", "quotes": ["q"]}}}
        encyclopedia.written_claims(record, ctx())
        self.assertEqual((record["claims"][0]["quote"], record["claims"][0]["field"]), ("q", "how_it_works"))

    def test_a_busy_host_leaves_the_record_for_later(self):
        record = {"id": "c/t", "name": "T", "entry": {"key": "c/t", "links": {}}}
        real, encyclopedia.fetch.page = encyclopedia.fetch.page, lambda e, c: None
        try:
            encyclopedia.fetch_page(record, ctx(cache="x"))
        finally:
            encyclopedia.fetch.page = real
        self.assertTrue(record["retry"])

class FailedCalls(unittest.TestCase):
    """A model call that failed is not an answer: the record is left for the next pass."""

    def claim(self, **extra):
        return {"name": "T", "field": "when_to_use", "sentence": "Use T to transcribe audio.", "quote": "", "scores": {}, **extra}

    def test_a_failed_writer_call(self):
        record = {"name": "T", "page": PAGE}
        encyclopedia.pick_claims(record, ctx())
        self.assertTrue(record["retry"])

    def test_a_failed_usefulness_call(self):
        for lanes in (DOWN, {**DOWN, "useful": "http://127.0.0.1:9"}):
            record = {"claims": [self.claim()]}
            claims.usefulness(record, ctx(lanes))
            self.assertTrue(record["retry"])

    def test_a_failed_subject_call(self):
        record = {"page": PAGE, "claims": [self.claim(verdict="release")]}
        claims.subject(record, ctx(cuts={"when_to_use": 0.5}))
        self.assertTrue(record["retry"])

    def test_a_reply_with_neither_yes_nor_no_is_an_answer_that_passes_nothing(self):
        from specialist_router import llm, write
        real = llm.post
        llm.post = lambda url, payload, timeout=0: {"choices": [{"logprobs": {"content": [{"top_logprobs": [{"token": "maybe", "logprob": 0}]}]}}]}
        try:
            self.assertEqual(write.useful_score("u", "T", "how_it_works", "T reads many kinds of audio files."), 0.0)
        finally:
            llm.post = real


class ChainInUse(unittest.TestCase):
    def test_needs_only_the_writer_and_the_judge(self):
        spec = tomllib.loads((ROOT / "pipelines" / "extractive.toml").read_text())
        engine.build(spec, {"writer": "u", "judge": "u"})


if __name__ == "__main__":
    unittest.main()
