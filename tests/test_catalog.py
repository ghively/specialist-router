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

    def test_a_missing_mlwiki_variable_says_what_to_set(self):
        saved = os.environ.pop("MLWIKI", None)
        try:
            with self.assertRaisesRegex(SystemExit, "MLWIKI is not set"):
                catalog.entries()
        finally:
            if saved is not None:
                os.environ["MLWIKI"] = saved


if __name__ == "__main__":
    unittest.main()
