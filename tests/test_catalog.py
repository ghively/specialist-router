import json
import os
import tempfile
import unittest
from pathlib import Path

from specialist_router import catalog


class Keys(unittest.TestCase):
    def test_keys_match_the_encyclopedia_including_bracketed_category_names(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "data").mkdir()
            (Path(d) / "data" / "catalog.json").write_text(json.dumps({"f": {"Document QA (legacy)": {"entries": [{"name": "UDOP"}]}}}))
            os.environ["MLWIKI"] = d
            self.assertEqual(list(catalog.entries()), ["documentqalegacy/udop"])


if __name__ == "__main__":
    unittest.main()
