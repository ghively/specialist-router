import unittest

from specialist_router import resolve


def entry(key, name, **links):
    return {"key": key, "name": name, "links": links}


class Urls(unittest.TestCase):
    def test_the_same_repository_written_differently_is_one(self):
        forms = ["https://github.com/Org/Repo", "http://www.github.com/org/repo.git", "https://github.com/org/repo/tree/main#x"]
        self.assertEqual({resolve.canonical(u) for u in forms}, {"github.com/org/repo"})

    def test_a_hub_dataset_is_not_a_model(self):
        self.assertNotEqual(resolve.canonical("https://huggingface.co/datasets/o/n"), resolve.canonical("https://huggingface.co/o/n"))

    def test_nothing_in_nothing_out(self):
        self.assertIsNone(resolve.canonical(""))


class Pairs(unittest.TestCase):
    def kinds(self, *entries):
        return {(p["a"], p["b"]): p["kind"] for p in resolve.pairs(entries)}

    def test_same_repository_and_same_name_is_a_duplicate(self):
        got = self.kinds(entry("a", "Splink", repo="https://github.com/x/splink"), entry("b", "splink", repo="https://github.com/x/splink/"))
        self.assertEqual(got, {("a", "b"): "duplicate"})

    def test_same_repository_with_different_names_is_a_shared_repository(self):
        got = self.kinds(entry("a", "YOLO detector", repo="https://github.com/x/y"), entry("b", "Pose estimator", repo="https://github.com/x/y"))
        self.assertEqual(got, {("a", "b"): "shared-repository"})

    def test_same_name_with_different_links_needs_a_person(self):
        got = self.kinds(entry("a", "Whisper.cpp", repo="https://github.com/x/w"), entry("b", "whisper cpp", repo="https://github.com/z/w2"))
        self.assertEqual(got, {("a", "b"): "same-name"})

    def test_unrelated_entries_make_no_pair(self):
        self.assertEqual(self.kinds(entry("a", "One", repo="https://github.com/a/a"), entry("b", "Two", repo="https://github.com/b/b")), {})


if __name__ == "__main__":
    unittest.main()
