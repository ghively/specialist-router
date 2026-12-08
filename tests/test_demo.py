"""The offline demo in examples/: the whole chain in use, with a stand-in model, then the release check."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Demo(unittest.TestCase):
    def test_releases_only_sentences_copied_from_the_example_page(self):
        with tempfile.TemporaryDirectory() as d:
            done = subprocess.run([sys.executable, str(ROOT / "examples" / "demo.py"), d], capture_output=True, text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            released = [json.loads(x) for x in (Path(d) / "out" / "demo" / "released.jsonl").read_text().splitlines()]
            pages = "".join(f.read_text() for f in (ROOT / "examples" / "pages").iterdir())
            self.assertEqual({r["field"] for r in released}, {"how_it_works", "when_to_use", "when_not_to_use"})
            for r in released:
                self.assertIn(r["sentence"], pages)


if __name__ == "__main__":
    unittest.main()
