import unittest

from specialist_router import write

PAGE = """---
licence: mit
---
# Alpha-7B
Alpha-7B is a small language model for chat.

## Training data
### BC5 corpus
This **manually curated** dataset is designed to [advance](x) disease name recognition.
More text here.
"""


class Surroundings(unittest.TestCase):
    def test_gives_heading_trail_and_neighbouring_lines(self):
        got = write.surroundings(PAGE, "This manually curated dataset is designed to advance disease name recognition.")
        self.assertIn("Alpha-7B > Training data > BC5 corpus", got)
        self.assertIn("More text here.", got)

    def test_a_later_sibling_heading_replaces_the_earlier_one(self):
        got = write.surroundings("# P\n## One\ntext\n## Two\nThe thing does a useful job here.\n", "The thing does a useful job here.")
        self.assertIn("Headings above it: P > Two\n", got)

    def test_a_sentence_that_is_not_on_the_page_gives_nothing(self):
        self.assertEqual(write.surroundings(PAGE, "Nothing like this is written anywhere."), "")


if __name__ == "__main__":
    unittest.main()
