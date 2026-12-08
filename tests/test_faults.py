"""Each test pins a fault found by reading the official documents of the models and tools."""
import json
import unittest

from specialist_router import check, community, engine, llm, parse, resolve, text, write
from specialist_router.steps import encyclopedia

OCC = ("find it<|query_analysis_end|><|source_analysis_start|><|source_id|>1 irrelevant <|source_id|>2 relevant<|source_analysis_end|>"
       "<|reasoning_start|>From <|source_id|>2 it follows.<|reasoning_end|><|status_start|> ANSWERABLE <|status_end|>"
       "<|answer_start|> It reads audio. <|answer_end|><|im_end|>")


class Writer(unittest.TestCase):
    def test_the_tagged_answer_of_the_writer_is_read_with_the_source_it_reasoned_from(self):
        self.assertEqual(write.parse_occ(OCC, 3), ("It reads audio.", [2]))

    def test_unanswerable_uncited_or_unfinished_answers_are_dropped(self):
        self.assertIsNone(write.parse_occ(OCC.replace("ANSWERABLE", "UNANSWERABLE"), 3))
        self.assertIsNone(write.parse_occ(OCC.replace("From <|source_id|>2 it", "It"), 3))
        self.assertIsNone(write.parse_occ(OCC, 1))
        self.assertIsNone(write.parse_occ(OCC.split("<|answer_start|>")[0], 3))

    def test_the_writer_is_asked_without_a_grammar_and_with_its_documents(self):
        sent = self.call(lambda: write.ask("u", "T", "how_it_works", ["a", "b"]),
                         {"choices": [{"finish_reason": "stop", "message": {"content": OCC}}]})
        self.assertNotIn("response_format", sent)
        self.assertEqual((sent["chat_template_kwargs"]["documents"], sent["max_tokens"]), ([{"text": "a"}, {"text": "b"}], 2048))

    def call(self, fn, reply):
        seen, real = {}, llm.post
        llm.post = lambda url, payload, timeout=0: seen.update(payload) or reply
        try:
            fn()
        finally:
            llm.post = real
        return seen


class Extractor(Writer):
    def test_the_template_goes_in_its_own_setting_and_the_page_body_is_the_message(self):
        page = "---\nlicense: mit\n---\n# T\nThe body."
        sent = self.call(lambda: llm.extract("u", {"licence": "verbatim-string"}, page),
                         {"choices": [{"message": {"content": "{}"}}]})
        self.assertEqual(sent["messages"], [{"role": "user", "content": "# T\nThe body."}])
        self.assertEqual(json.loads(sent["chat_template_kwargs"]["template"]), {"licence": "verbatim-string"})
        self.assertEqual(sent["max_tokens"], 2048)


class Text(unittest.TestCase):
    def test_long_paragraphs_are_cut_into_pieces_and_nothing_is_lost(self):
        source = "start " + "word " * 900 + "the end"
        parts = text.chunks(source, 1200)
        self.assertTrue(all(len(p) <= 1200 for p in parts))
        self.assertEqual(" ".join(" ".join(parts).split()), " ".join(source.split()))

    def test_a_number_inside_a_bigger_number_does_not_count(self):
        self.assertFalse(check.numbers_present("It has 2 modes.", "released in 2012 with 12 layers"))
        self.assertTrue(check.numbers_present("It needs 1500 MB.", "needs 1,500 MB"))

    def test_a_project_name_must_stand_as_words(self):
        comments = [{"url": "a", "text": "we embarked on it"}, {"url": "b", "text": "Bark sounds good"}]
        self.assertEqual([c["url"] for c in community.named("Bark", comments)], ["b"])
        self.assertEqual(len(community.named("whisper.cpp", [{"url": "c", "text": "I run Whisper cpp daily"}])), 1)

    def test_names_in_other_scripts_do_not_collapse_together(self):
        entries = [{"key": "a", "name": "通义", "links": {}}, {"key": "b", "name": "混元", "links": {}}]
        self.assertEqual(resolve.pairs(entries), [])


class Sample(unittest.TestCase):
    """Faults seen in the first real run."""

    def test_table_cells_are_not_prose_to_write_from(self):
        page = "# T\n\nT reads audio.\n\n| Task | Set |\n|---|---|\n| SIQA | GSM8K |\n"
        body = " ".join(s["text"] for s in parse.page(page)["sections"])
        self.assertIn("T reads audio.", body)
        self.assertNotIn("SIQA", body)

    def test_a_three_letter_name_is_too_ambiguous_to_search_by(self):
        comments = [{"url": "a", "text": "the AMT credit on ISOs"}, {"url": "b", "text": "AMT is slow", "own_tracker": True}]
        self.assertEqual([c["url"] for c in community.named("AMT (All-Pairs Transforms)", comments)], ["b"])


class Screen(unittest.TestCase):
    def run_quotes(self, lanes, answers):
        record = {"name": "T", "comments": [{"url": "u", "text": "T is fine"}, {"url": "v", "text": "T mail me at a@b.c"}]}
        team = engine.Team(lanes, post=lambda url, payload, timeout=0: {"result": answers[url.rsplit("/", 1)[1]]})
        encyclopedia.quotes(record, engine.Context(team, {}))
        return [q["url"] for q in record["quotes"]]

    ANSWERS = {"rerank": [1.0, 0.9], "tag": [["praise", 0.9], ["praise", 0.9]], "screen": [True, False]}

    def test_quotes_are_published_only_after_the_screen_passes_them(self):
        lanes = {k: "http://x" for k in self.ANSWERS}
        self.assertEqual(self.run_quotes(lanes, self.ANSWERS), ["u"])

    def test_without_a_working_screen_no_quote_is_published(self):
        self.assertEqual(self.run_quotes({"rerank": "http://x", "tag": "http://x"}, self.ANSWERS), [])


if __name__ == "__main__":
    unittest.main()


class Queue(unittest.TestCase):
    def test_unwritten_entries_and_held_guides_take_turns(self):
        entries = {k: {"name": k, "popularity": 0} for k in ("a", "b", "c", "h", "i")}
        real = encyclopedia.catalog.entries, encyclopedia.catalog.held_guides
        encyclopedia.catalog.entries, encyclopedia.catalog.held_guides = lambda: entries, lambda: {"h": {}, "i": {}}
        try:
            got = [r["id"] for r in encyclopedia.queue({})]
        finally:
            encyclopedia.catalog.entries, encyclopedia.catalog.held_guides = real
        self.assertEqual(got, ["a", "h", "b", "i", "c"])
