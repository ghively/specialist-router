"""The router. A pipeline is a file naming a record source and stages; nothing here knows what the records are about.

Usage: python -m specialist_router.engine pipelines/NAME.toml --lanes lanes.json --out out/NAME [--limit N] [--batch 20] [--forever]

A source is `fn(params) -> records`, each with a unique "id" (and optionally a "version": a changed version is done again).
A step is `fn(record, ctx)` that adds to the record. `step.roles` names the lanes it calls; a stage may point a role elsewhere.
A stage may set: after (stage ids), when / unless (a record key), workers, lanes, with (settings).
A step that fails is noted on the record. A record marked "retry" is left for the next pass.
Finished records go to <out>/results.jsonl, timings to <out>/speed.json."""
import argparse
import importlib
import itertools
import json
import sys
import threading
import time
import tomllib
import warnings
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

from specialist_router import llm


class SpecError(Exception):
    pass


class Outage(Exception):
    pass


class Team:
    """Lanes are addresses. Several addresses for one lane are used in turn; a failing one is passed over."""

    def __init__(self, lanes, post=None):
        self.lanes = {k: v if isinstance(v, list) else [v] for k, v in lanes.items()}
        self.post = post or llm.post
        self.turn = {k: itertools.count() for k in self.lanes}
        self.ok, self.failed, self.reasons = Counter(), Counter(), Counter()
        self.lock = threading.Lock()

    def call(self, lane, fn):
        """fn(url) on the lane's next address, then on the others. None when all fail: a missing answer never passes anything."""
        urls, start = self.lanes[lane], next(self.turn[lane])
        for i in range(len(urls)):
            url = urls[(start + i) % len(urls)].rstrip("/")
            try:
                result = fn(url)
            except Exception as e:
                with self.lock:
                    self.reasons[f"{lane}: {type(e).__name__}"] += 1
                continue
            with self.lock:
                self.ok[lane] += 1
            return result
        with self.lock:
            self.failed[lane] += 1
        return None

    def worker(self, lane, payload, timeout=600):
        return self.call(lane, lambda url: self.post(f"{url}/{lane}", payload, timeout)["result"])


class Context:
    def __init__(self, team, stage):
        self.team, self.params, self.names = team, stage.get("with", {}), stage.get("lanes", {})

    def lane(self, role):
        return self.names.get(role, role)

    def has(self, role):
        return self.lane(role) in self.team.lanes

    def worker(self, role, payload, timeout=600):
        return self.team.worker(self.lane(role), payload, timeout)

    def chat(self, role, fn, *args):
        return self.team.call(self.lane(role), lambda url: fn(url, *args))


def resolve(name):
    try:
        module, attribute = name.split(":")
        return getattr(importlib.import_module(module), attribute)
    except (ValueError, ImportError, AttributeError) as e:
        raise SpecError(f"no step or source called {name!r}: {e}") from None


def build(spec, lanes):
    """Check the whole pipeline before anything runs."""
    stages = {}
    for s in spec.get("stage", []):
        if s["id"] in stages:
            raise SpecError(f"stage {s['id']!r} appears twice")
        stages[s["id"]] = {**s, "fn": resolve(s["use"])}
    for s in stages.values():
        for before in s.get("after", []):
            if before not in stages:
                raise SpecError(f"stage {s['id']!r} comes after unknown stage {before!r}")
        for role in getattr(s["fn"], "roles", ()):
            if (lane := s.get("lanes", {}).get(role, role)) not in lanes:
                raise SpecError(f"stage {s['id']!r} has no lane {lane!r} in the lanes file")
    graph = {k: s.get("after", []) for k, s in stages.items()}
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as e:
        raise SpecError(f"stages wait on each other in a circle: {e.args[1]}") from None
    return {"name": spec["name"], "source": resolve(spec["source"]["use"]), "source_params": spec["source"].get("with", {}),
            "stages": stages, "graph": graph, "drop": spec.get("drop", []), "lanes": lanes}


def wanted(record, stage):
    if stage.get("when") and not record.get(stage["when"]):
        return False
    return not (stage.get("unless") and record.get(stage["unless"]))


def apply(records, stage, team):
    ctx = Context(team, stage)

    def one(record):
        try:
            stage["fn"](record, ctx)
        except Exception as e:  # one bad record must not stop the line
            record.setdefault("errors", []).append(f"{stage['id']}: {type(e).__name__}: {e}"[:300])
    jobs = [r for r in records if not r.get("retry") and wanted(r, stage)]
    start = time.time()
    with ThreadPoolExecutor(stage.get("workers", 1)) as pool:
        list(pool.map(one, jobs))
    return len(jobs), time.time() - start


def batch_run(pipeline, records, team, totals):
    """Stages whose predecessors are done run side by side."""
    order = TopologicalSorter(pipeline["graph"])
    order.prepare()
    with ThreadPoolExecutor(max(1, len(pipeline["stages"]))) as pool:
        while order.is_active():
            ready = order.get_ready()
            done = pool.map(lambda k: apply(records, pipeline["stages"][k], team), ready)
            for k, (items, seconds) in zip(ready, done):
                totals[k][0] += seconds
                totals[k][1] += items
                order.done(k)


def mark(record):
    return f"{record['id']}@{record.get('version', '')}"


def done_marks(log):
    """Marks of the records already in results.jsonl. A line cut off by a crash is skipped with a warning, not fatal."""
    done = set()
    if not Path(log).exists():
        return done
    for n, line in enumerate(Path(log).read_text().splitlines(), 1):
        if not line.strip():
            continue
        try:
            done.add(mark(json.loads(line)))
        except (ValueError, KeyError, TypeError):
            warnings.warn(f"{log} line {n} is not a finished record (cut off by a crash?); skipping it", stacklevel=2)
    return done


def run(pipeline, out, limit=0, batch=20, say=lambda text: None):
    """One pass over everything the source offers that is not already done. Returns how many records were finished."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    log = out / "results.jsonl"
    done = done_marks(log)
    todo = [r for r in pipeline["source"](pipeline["source_params"]) if mark(r) not in done][: limit or None]
    say(f"{pipeline['name']}: {len(done)} done, {len(todo)} to do")
    totals = {k: [0.0, 0] for k in pipeline["stages"]}
    start, count = time.time(), 0
    for at in range(0, len(todo), batch):
        records = [dict(r) for r in todo[at:at + batch]]
        team = Team(pipeline["lanes"])
        batch_run(pipeline, records, team, totals)
        if down := sorted(k for k in team.failed if not team.ok[k]):
            raise Outage(f"lane {', '.join(down)} answered nothing: {dict(team.reasons)}")
        finished = [{k: v for k, v in r.items() if k not in pipeline["drop"]} for r in records if not r.get("retry")]
        with log.open("a") as f:
            if f.tell() and not log.read_text().endswith("\n"):
                f.write("\n")  # a crash cut the last line off: do not glue the next record onto it
            f.write("".join(json.dumps(r) + "\n" for r in finished))
        count += len(finished)
        elapsed = time.time() - start
        per = elapsed / max(count, 1)
        speed = {"entries": count, "seconds": round(elapsed, 1), "seconds_per_entry": round(per, 2), "entries_per_hour": round(3600 / per),
                 "hours_left": round(max(len(todo) - at - batch, 0) * per / 3600, 1),
                 "stages": {k: {"seconds": round(s, 1), "items": n, "seconds_per_item": round(s / n, 3) if n else None}
                            for k, (s, n) in totals.items()},
                 "failures": dict(team.reasons)}
        (out / "speed.json").write_text(json.dumps(speed, indent=1))
        say(f"{count}/{len(todo)} done, {speed['seconds_per_entry']} s each, {speed['entries_per_hour']}/h, about {speed['hours_left']} h left")
    return count


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pipeline")
    ap.add_argument("--lanes", default="lanes.json")
    ap.add_argument("--out")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", type=int, default=20)
    ap.add_argument("--forever", action="store_true", help="keep going: look again when idle, wait out outages")
    ap.add_argument("--sleep", type=int, default=600)
    ap.add_argument("--check", action="store_true", help="only check the pipeline file and lanes")
    args = ap.parse_args()
    say = lambda text: print(time.strftime("%H:%M:%S"), text, flush=True)
    try:
        pipeline = build(tomllib.loads(Path(args.pipeline).read_text()), json.loads(Path(args.lanes).read_text()))
    except SpecError as e:
        sys.exit(f"pipeline error: {e}")
    if args.check:
        return say(f"{pipeline['name']}: {len(pipeline['stages'])} stages, fine")
    out = args.out or f"out/{pipeline['name']}"
    while True:
        try:
            count = run(pipeline, out, args.limit, args.batch, say)
        except Outage as e:
            if not args.forever:
                sys.exit(str(e))
            say(f"outage, waiting: {e}")
            count = 0
        if not args.forever:
            return
        if not count:
            time.sleep(args.sleep)


if __name__ == "__main__":
    main()
