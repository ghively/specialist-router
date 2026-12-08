"""Stage 5: is this the same thing as something already in the catalog? Links first, names second. No model."""
import itertools
import re
from collections import defaultdict
from urllib.parse import urlsplit

from rapidfuzz import fuzz

SAME_NAME = 90


def canonical(url):
    """host/owner/name in lower case for code and model hosts; host/path for anything else."""
    if not url:
        return None
    u = urlsplit(url.strip())
    host = u.netloc.lower().removeprefix("www.")
    parts = [p for p in u.path.lower().split("/") if p]
    if host in ("github.com", "gitlab.com", "huggingface.co", "hf.co"):
        keep = 3 if parts[:1] and parts[0] in ("datasets", "spaces", "collections") else 2
        parts = parts[:keep]
        if parts:
            parts[-1] = parts[-1].removesuffix(".git")
        host = "huggingface.co" if host == "hf.co" else host
    return "/".join([host, *parts]) if host else None


def flat(name):
    return re.sub(r"[\W_]+", "", name.lower())


def pairs(entries):
    """entries: [{"key", "name", "links": {kind: url}}] -> [{"a", "b", "kind", "score", "link"}]"""
    by_link, by_name = defaultdict(list), defaultdict(list)
    for e in entries:
        for kind in ("repo", "hf"):
            link = canonical((e.get("links") or {}).get(kind))
            if link:
                by_link[link].append(e)
        if flat(e["name"]):
            by_name[flat(e["name"])].append(e)
    found = {}
    for link, group in by_link.items():
        for a, b in itertools.combinations({e["key"]: e for e in group}.values(), 2):
            score = fuzz.ratio(flat(a["name"]), flat(b["name"]))
            found[(a["key"], b["key"])] = {"kind": "duplicate" if score >= SAME_NAME else "shared-repository", "score": score, "link": link}
    for group in by_name.values():
        for a, b in itertools.combinations(group, 2):
            if (a["key"], b["key"]) not in found and (b["key"], a["key"]) not in found:
                found[(a["key"], b["key"])] = {"kind": "same-name", "score": 100.0, "link": None}
    return [{"a": a, "b": b, **v} for (a, b), v in found.items()]
