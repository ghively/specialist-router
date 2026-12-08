"""Cases taken from labelled development sources."""
import unittest

from specialist_router import useful
from specialist_router.steps import encyclopedia


class Unfit(unittest.TestCase):
    def test_sentences_that_say_nothing_or_sit_in_the_wrong_field_are_named(self):
        for field, name, sentence in (
                ("when_to_use", "AnimeInterp", "AnimeInterp is a program."),
                ("when_to_use", "BitNetMCU", "BitNetMCU is a small image classifier."),
                ("how_it_works", "FILM (Frame Interpolation)", "FILM achieves state-of-the-art results."),
                ("when_to_use", "EMA-VFI", "EMA-VFI compares its method with other methods."),
                ("when_not_to_use", "T", "The sources do not contain information regarding limitations or unsuitable uses."),
                ("when_not_to_use", "One-bit Bonsai", "Commenters report hallucinations in 1-bit Bonsai."),
                ("when_not_to_use", "BitNet", "The README advises further testing first.")):
            self.assertIsNotNone(useful.unfit(field, name, sentence), sentence)

    def test_real_content_passes(self):
        for field, name, sentence in (
                ("how_it_works", "AnimeInbet", "AnimeInbet turns raster line drawings into graphs of endpoints and matches them."),
                ("when_to_use", "AMT", "Use AMT to make video from at least two frames."),
                ("when_not_to_use", "THA3", "THA3 is not suited to input images without a visible head.")):
            self.assertIsNone(useful.unfit(field, name, sentence), sentence)


class Limits(unittest.TestCase):
    def test_what_not_to_use_it_for_is_written_only_from_stated_limitations(self):
        asked = {}
        ctx = type("C", (), {"worker": lambda self, role, payload: [1.0] * len(payload["texts"])})()
        record = {"name": "T", "passages": ["a", "b"], "limitations": ""}
        encyclopedia.select(record, ctx)
        self.assertNotIn("when_not_to_use", record["selected"])
        record["limitations"] = "T cannot read handwriting."
        encyclopedia.select(record, ctx)
        self.assertEqual(record["selected"]["when_not_to_use"], ["T cannot read handwriting."])


if __name__ == "__main__":
    unittest.main()
