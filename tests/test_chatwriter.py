import unittest

from specialist_router import llm, write


class ChatWriter(unittest.TestCase):
    def reply(self, content):
        seen, real = {}, llm.post
        llm.post = lambda url, payload, timeout=0: seen.update(payload) or {"choices": [{"finish_reason": "stop", "message": {"content": content}}]}
        try:
            return write.ask_chat("u", "T", "when_to_use", ["T reads audio files.", "T runs on a laptop."]), seen
        finally:
            llm.post = real

    def test_the_passages_and_the_rules_are_sent_and_whole_sentences_come_back(self):
        got, seen = self.reply("T reads many kinds of audio files. to run on a laptop")
        self.assertEqual(got, ("T reads many kinds of audio files.", [1, 2]))
        text = seen["messages"][0]["content"]
        self.assertIn("[1] T reads audio files.", text)
        self.assertIn("NONE", text)
        self.assertEqual(seen["chat_template_kwargs"], {"enable_thinking": False})

    def test_none_means_nothing_to_say(self):
        self.assertIsNone(self.reply("NONE")[0])


if __name__ == "__main__":
    unittest.main()


class PageWriter(unittest.TestCase):
    def test_sentences_about_what_the_passages_do_not_say_are_not_claims(self):
        for s in ("The passages do not state any limits for the WHAM project.",
                  "The provided text does not mention any other unsuitable uses.",
                  "No limitations are stated in the page for this project."):
            self.assertFalse(write.whole(s), s)
        self.assertTrue(write.whole("WHAM estimates human motion from video in a world frame."))

    def test_the_whole_page_goes_to_the_writer_and_claims_are_checked_against_it(self):
        from specialist_router.steps import encyclopedia
        seen = []
        record = {"name": "T", "page": "x" * 20000, "limitations": ""}

        class Ctx:
            def chat(self, role, fn, name, field, passages):
                seen.append((role, field, len(passages), len(passages[0])))
                return ("T reads many kinds of audio files.", [1])

        encyclopedia.compose_page(record, Ctx())
        self.assertEqual({f for _, f, _, _ in seen}, {"how_it_works", "when_to_use", "when_not_to_use"})
        self.assertTrue(all(n == 1 and size <= write.PAGE_CHARS for _, _, n, size in seen))
        self.assertEqual(record["written"]["how_it_works"], {"text": "T reads many kinds of audio files.", "quotes": []})
