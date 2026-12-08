"""The no-pipeline arm: the same model and the same writing rules, but handed the start of the whole page instead of the passages the
pipeline selects. Entries are those of an earlier writer_test file. Usage: python ops/wholepage_test.py <w-file> <url> <out> [--chars 14000]"""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from specialist_router import write  # noqa: E402

src, url, out = sys.argv[1:4]
chars = int(sys.argv[sys.argv.index("--chars") + 1]) if "--chars" in sys.argv else 14000
done, seen = [], set()
sink = open(out, "w")
for r in map(json.loads, open(src)):
    if r["id"] in seen:
        continue
    seen.add(r["id"])
    f = Path("out/pages") / (hashlib.sha1(r["id"].encode()).hexdigest()[:20] + ".md")
    if not f.exists():
        continue
    page = f.read_text()[:chars]
    for field in ("how_it_works", "when_to_use", "when_not_to_use"):
        try:
            got = write.ask_chat(url, r["name"], field, [page])
        except Exception as e:  # a slow or failed call loses one field, not the run
            print("skipped", r["id"], field, type(e).__name__, flush=True)
            continue
        if got:
            row = {"id": r["id"], "name": r["name"], "field": field, "variant": "9b-whole-page", "text": got[0], "passages": [page]}
            done.append(row)
            sink.write(json.dumps(row) + "\n")
            sink.flush()
print(len(seen), "entries,", len(done), "fields written")
