"""Faults seen in the live run's footprints and quotes."""
import unittest

from specialist_router import community, facts


class Footprint(unittest.TestCase):
    def test_no_estimate_where_the_formula_does_not_hold_or_a_figure_is_recorded(self):
        self.assertEqual(facts.estimate({"name": "T", "params": "8B"}, "8B"), 5.3)
        self.assertIsNone(facts.estimate({"name": "T", "params": "8B", "footprint_gb": 3.0}, "8B"))
        self.assertIsNone(facts.estimate({"name": "Bonsai (1.7B / 4B / 8B)", "params": "1.7B, 4B, 8B"}, "1.7B"))
        self.assertIsNone(facts.estimate({"name": "Llama3-8B-1.58-100B-tokens", "params": "8B fine-tuned to 1.58 bit"}, "8B"))
        self.assertIsNone(facts.estimate({"name": "TriLM", "params": "ternary, 3B"}, "3B"))


FILM = {"name": "FILM (Frame Interpolation for Large Motion)", "category": "Video frame interpolation",
        "links": {"repo": "https://github.com/google-research/frame-interpolation"}}


class PlainNames(unittest.TestCase):
    def urls(self, name, entry, *texts):
        got = community.named(name, [{"url": str(i), "text": t} for i, t in enumerate(texts)], community.context(entry))
        return [c["url"] for c in got]

    def test_a_name_that_is_an_ordinary_word_needs_the_subject_too(self):
        self.assertEqual(self.urls(FILM["name"], FILM,
                                   "For me it wasn't him as much as the songs in the film.",
                                   "Magic Leap, multiple positions, film and computer vision engineers wanted",
                                   "FILM handled frame interpolation with large motion better for me",
                                   "see google-research/frame-interpolation, FILM is good"), ["2", "3"])

    def test_a_distinctive_name_stands_on_its_own(self):
        entry = {"name": "ToonCrafter", "category": "Animation", "links": {}}
        self.assertEqual(self.urls("ToonCrafter", entry, "how is this different from ToonCrafter?"), ["0"])


if __name__ == "__main__":
    unittest.main()
