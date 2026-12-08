"""Stage 0: one work order for each thing missing from each entry. No model."""

FIELDS = ("licence", "released", "footprint_gb", "params", "community_links", "guide")
KEY = {"guide": "buildout"}


def missing(value):
    return value in (None, "", [], {}, "n/a", "unknown", False)


def orders(entries):
    """entries: {key: entry} -> [{"key", "field", "priority"}], most popular first."""
    rank = lambda e: e.get("popularity") if isinstance(e.get("popularity"), (int, float)) else 0
    out = [{"key": k, "field": f, "priority": rank(e)} for k, e in entries.items() for f in FIELDS if missing(e.get(KEY.get(f, f)))]
    return sorted(out, key=lambda o: (-o["priority"], o["key"], o["field"]))
