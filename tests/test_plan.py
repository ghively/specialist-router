import unittest

from specialist_router import plan

ENTRIES = {"a": {"name": "A", "popularity": 5, "licence": "MIT", "released": "2025-01", "footprint_gb": 1, "params": "1M",
                 "community_links": ["u"], "buildout": True},
           "b": {"name": "B", "popularity": 50, "licence": "", "released": "n/a"}}


class Orders(unittest.TestCase):
    def test_one_order_per_missing_field_and_none_for_complete_entries(self):
        got = plan.orders(ENTRIES)
        self.assertEqual({o["key"] for o in got}, {"b"})
        self.assertEqual({o["field"] for o in got}, {"licence", "released", "footprint_gb", "params", "community_links", "guide"})

    def test_popular_entries_come_first(self):
        more = {**ENTRIES, "c": {"name": "C", "popularity": 900}}
        self.assertEqual(plan.orders(more)[0]["key"], "c")


if __name__ == "__main__":
    unittest.main()
