"""Run the sentence picker over saved pages and write the claims for blind labelling.
Usage: python ops/pick_test.py <pages dir> <names.json: {page file: project name}> <url> <out.jsonl>"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, ".")
from specialist_router import write  # noqa: E402

pages, names, url, out = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), sys.argv[3], sys.argv[4]


def one(f):
    cands = write.candidates((pages / f).read_text()[: write.PAGE_CHARS])
    return f, cands, write.pick(url, names[f], cands) if cands else {}


with ThreadPoolExecutor(2) as pool, open(out, "w") as o:
    for f, cands, got in pool.map(one, sorted(names)):
        o.write(json.dumps({"page_file": f, "name": names[f], "candidates": len(cands), "picked": got}) + "\n")
        o.flush()
