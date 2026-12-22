"""The release step's last check: a sentence goes out only when its words are on the page it was picked from."""
import unittest

from specialist_router.text import on_page, words

PAGE = words("# Tool\nA **smart** [router](https://example.com) for _small_ models. Работает без сети. It's fast.")


class OnPage(unittest.TestCase):
    def test_case_markup_and_punctuation_do_not_count(self):
        for sentence in ("A smart router for small models.", "a SMART router, for small models", "It's fast!"):
            self.assertTrue(on_page(sentence, PAGE), sentence)

    def test_only_whole_words_match(self):
        self.assertFalse(on_page("art router for small models", PAGE))
        self.assertFalse(on_page("A smart router for small mode", PAGE))

    def test_other_alphabets_are_compared_too(self):
        self.assertTrue(on_page("Работает без сети.", PAGE))
        self.assertFalse(on_page("Работает только в сети.", PAGE))

    def test_a_sentence_without_words_is_never_on_the_page(self):
        for sentence in ("", "...", "**"):
            self.assertFalse(on_page(sentence, PAGE))


if __name__ == "__main__":
    unittest.main()
