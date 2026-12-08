"""Run every stage that needs no model over the whole catalog and time each one.
Usage: MLWIKI=<checkout> python -m specialist_router.nomodel [--pages N] [--out out]"""
import argparse
import json
import time
from collections import Counter
from pathlib import Path

from specialist_router import catalog, fetch, graph, parse, plan, resolve


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pages", type=int, default=0, help="limit how many pages to fetch (0: all entries missing something)")
    ap.add_argument("--out", default="out")
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(exist_ok=True)
    speed, clock = {}, time.time()

    def lap(name, items):
        nonlocal clock
        took = time.time() - clock
        speed[name] = {"items": items, "seconds": round(took, 1), "per_second": round(items / max(took, 1e-3))}
        print(f"{name:22} {items:>7} items {took:8.1f} s {speed[name]['per_second']:>7}/s", flush=True)
        clock = time.time()

    entries = catalog.entries()
    orders = plan.orders(entries)
    lap("plan", len(entries))
    pairs = resolve.pairs(entries.values())
    lap("duplicates", len(entries))
    repos = {k: r for k, e in entries.items() if (r := catalog.hub_repo(e))}
    fam = catalog.family()
    links = graph.edges(repos, fam)
    missing = graph.missing_parents(repos, fam)
    rank, groups = graph.ranking(links)
    lap("relationships", len(entries))
    wanted = list(dict.fromkeys(o["key"] for o in orders))
    wanted = wanted[: args.pages] if args.pages else wanted
    got = fetch.pages([entries[k] for k in wanted], out / "pages")
    lap("fetch pages", len(wanted))
    usable = {k: v for k, v in got.items() if v and len(v) >= 500}
    parsed = {}
    for k, text in usable.items():
        p = parse.page(text)
        parsed[k] = {"install": p["install"], "example": p["example"], "limitations": p["limitations"],
                     "licence": p["meta"].get("license"), "base_model": p["meta"].get("base_model"), "links": p["links"][:200]}
    lap("parse pages", len(usable))

    need = {(o["key"], o["field"]) for o in orders}
    filled = Counter()
    for k, p in parsed.items():
        filled["install command"] += bool(p["install"])
        filled["example"] += bool(p["example"])
        filled["stated limitations"] += bool(p["limitations"])
        filled["missing licence found"] += (k, "licence") in need and bool(p["licence"]) and p["licence"] != "other"
    result = {"entries": len(entries), "work_orders": dict(Counter(o["field"] for o in orders)),
              "pairs": dict(Counter(p["kind"] for p in pairs)), "edges": len(links), "communities": len(groups),
              "missing_parents": len(missing), "pages_asked": len(wanted), "pages_usable": len(usable),
              "busy": sum(v is None for v in got.values()), "found": dict(filled), "speed": speed}
    (out / "nomodel.json").write_text(json.dumps(result, indent=1))
    (out / "orders.json").write_text(json.dumps(orders))
    (out / "parsed.json").write_text(json.dumps(parsed))
    (out / "pairs.json").write_text(json.dumps(pairs, indent=1))
    (out / "missing_parents.json").write_text(json.dumps(missing[:500]))
    print(json.dumps({k: v for k, v in result.items() if k != "speed"}, indent=1))


if __name__ == "__main__":
    main()
