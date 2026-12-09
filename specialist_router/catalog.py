"""Reading the catalog being worked on. Set MLWIKI to a checkout of the encyclopedia. It is only ever read."""
import glob
import json
import os
import re
from pathlib import Path


def root():
    where = os.environ.get("MLWIKI")
    if not where:
        raise SystemExit("MLWIKI is not set: point it at a checkout of the mlwiki encyclopedia (it is only read).")
    return Path(where)


def entries():
    out = {}
    for family in json.loads((root() / "data" / "catalog.json").read_text()).values():
        for category, block in family.items():
            for e in block["entries"]:
                key = f"{re.sub(r'[^a-z0-9]', '', category.lower())}/{re.sub(r'[^a-z0-9]', '', e['name'].lower())}"
                out[key] = {**e, "key": key, "category": category}
    return out


def hub_repo(entry):
    m = re.match(r"https?://(?:huggingface\.co|hf\.co)/(?!datasets/|spaces/|collections/)([^/?#]+/[^/?#]+)",
                 (entry.get("links") or {}).get("hf") or "")
    return m.group(1) if m else None


def family():
    return json.loads((root() / "research" / "family.json").read_text())


def held_guides():
    out = {}
    for f in glob.glob(str(root() / "research" / "held" / "??????????.json")):
        out.update(json.loads(Path(f).read_text()))
    return out
