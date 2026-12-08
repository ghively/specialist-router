import unittest

from specialist_router import traindata

PAGE = ["Whisper may transcribe speech in 99 languages. It is not suitable for live captioning on small machines.",
        "The model can run on a laptop processor with about 4 GB of memory."]


class Distortions(unittest.TestCase):
    def test_negation_is_added_or_removed(self):
        self.assertEqual(traindata.negate("It is fast."), "It is not fast.")
        self.assertEqual(traindata.negate("It is not suitable for audio."), "It is suitable for audio.")
        self.assertIsNone(traindata.negate("Fast tool."))

    def test_a_number_is_changed(self):
        out = traindata.renumber("It knows 99 languages.")
        self.assertNotRegex(out, r"\b99\b")
        self.assertIsNone(traindata.renumber("It knows many languages."))

    def test_a_hedge_is_dropped(self):
        self.assertEqual(traindata.unhedge("It needs about 4 GB."), "It needs 4 GB.")
        self.assertIsNone(traindata.unhedge("It needs 4 GB."))

    def test_pairs_hold_copied_sentences_as_true_and_damaged_ones_as_false(self):
        sources = [("e1", "Whisper", PAGE), ("e2", "Bark", ["Bark generates music and speech from a short written prompt."])]
        got = traindata.pairs(sources, seed=1)
        true = [g for g in got if g["label"]]
        self.assertTrue(true and all(g["claim"] in g["premise"] for g in true))
        false = [g for g in got if not g["label"]]
        self.assertTrue(false and all(g["claim"] not in g["premise"] for g in false))
        self.assertGreaterEqual({g["kind"] for g in false}, {"negated", "number", "hedge", "foreign", "boast"})
        self.assertEqual(got, traindata.pairs(sources, seed=1))


if __name__ == "__main__":
    unittest.main()
