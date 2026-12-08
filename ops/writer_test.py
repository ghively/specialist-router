"""Same passages, different writers. Takes entries the chain already wrote, rewrites each field with a chat model, and puts all
versions into one sheet with the writer's name hidden behind a code, for labelling. Usage: python ops/writer_test.py <results.jsonl>
<server url> <variant name> <out.jsonl> [--max 60]"""
import json
import random
import re
import sys

sys.path.insert(0, ".")
from specialist_router import write  # noqa: E402

results, url, variant, out = sys.argv[1:5]
limit = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 60
records = [r for r in map(json.loads, open(results)) if r.get("written")]
random.Random(4).shuffle(records)
rows = []
for r in records[:limit]:
    for field, old in r["written"].items():
        new = write.ask_chat(url, r["name"], field, old["quotes"]) if variant != "occ" else (old["text"], None)
        if new:
            rows.append({"id": r["id"], "name": r["name"], "field": field, "variant": variant, "text": new[0], "passages": old["quotes"]})
open(out, "w").write("".join(json.dumps(x) + "\n" for x in rows))
print(variant, len(rows), "fields written for", len(records[:limit]), "entries")
