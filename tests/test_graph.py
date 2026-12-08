import unittest

from specialist_router import graph

REPOS = {"e1": "o/child1", "e2": "o/child2", "e3": "o/known"}
FAMILY = {"o/child1": [["finetune", "p/missing"]], "o/child2": [["quantized", "p/missing"], ["finetune", "o/known"]]}


class Graph(unittest.TestCase):
    def test_links_between_known_entries_become_edges(self):
        self.assertEqual(graph.edges(REPOS, FAMILY), [("e2", "e3", "finetune")])

    def test_parents_absent_from_the_catalog_are_ranked_by_children(self):
        self.assertEqual(graph.missing_parents(REPOS, FAMILY), [("p/missing", 2)])


if __name__ == "__main__":
    unittest.main()
