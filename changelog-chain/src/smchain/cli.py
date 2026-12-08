"""Command line: `smchain <command>`. Run `smchain --help` for the list."""

from __future__ import annotations

import argparse
import csv
import json
import pickle
import sys
from datetime import datetime, timezone
from pathlib import Path

from .bench import build_llms, load_config, run_bench
from .catalog import KIND_IDS, NONE_TICKET
from .chain import Runner, World
from .generate import generate, read_jsonl
from .gitsource import build_repo, read_events
from .mask import Masker, resolve_salt

ROOT = Path(__file__).resolve().parents[2]
CSV_COLS = ["event_id", "when", "service", "file", "what_changed", "kind", "ticket_guess", "other_guesses", "sure",
            "your_ticket", "your_kind"]


def cmd_generate(a) -> None:
    out = Path(a.out)
    s = generate(out, a.events, a.seed)
    build_repo(out, out / "infra-config")
    print(f"wrote {s['events']} changes and {s['tickets']} tickets to {out} (git repo: {out / 'infra-config'})")


def cmd_bench(a) -> None:
    cfg = load_config(a.config)
    if a.mode:
        cfg["mode"] = a.mode
    if a.trace:
        Path(a.trace).unlink(missing_ok=True)
        cfg["_trace"] = a.trace
    modes = tuple(a.modes.split(",")) if a.modes else ("classic", "chain", "large")
    r = run_bench(cfg, Path(a.data), Path(a.out), modes=modes, limit=a.limit, sweep=None if not a.no_sweep else False)
    print((Path(a.out) / "report.md").read_text())
    if any(r[m]["leaks_in_written_rows"] for m in modes):
        print("FAIL: something sensitive reached the change log", file=sys.stderr)
        sys.exit(2)


def cmd_page(a) -> None:
    from .page import build_page

    build_page(Path(a.results) / "metrics.json", Path(a.out))
    print(f"wrote {a.out}")


def cmd_demo(a) -> None:
    data, res = Path(a.data), Path(a.out)
    if not (data / "commits.jsonl").exists():
        cmd_generate(argparse.Namespace(out=str(data), events=600, seed=7))
    cfg = load_config(a.config)
    cfg["mode"] = "sim"
    run_bench(cfg, data, res, progress=True)
    print((res / "report.md").read_text())
    from .page import build_page

    build_page(res / "metrics.json", Path(a.page))
    print(f"demo page: {a.page}")


# ---------------------------------------------------------------- day-to-day use
def _load_state(path: Path) -> dict:
    if path.exists():
        with path.open("rb") as fh:
            return pickle.load(fh)
    return {"last_sha": None, "pending": {}, "learned": set(), "models": None}


def _save_state(path: Path, st: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("wb") as fh:
        pickle.dump(st, fh)
    tmp.replace(path)


def _runner(a, cfg: dict) -> Runner:
    mode = "classic" if a.no_llm else "chain"
    truth = ticket_truth = {}
    if cfg.get("mode") == "sim" and not a.no_llm:
        d = Path(a.tickets).parent
        truth = {t["event_id"]: t for t in read_jsonl(d / "truth.jsonl")}
        ticket_truth = {t["id"]: t for t in read_jsonl(d / "ticket_truth.jsonl")}
    return Runner(mode, cfg, build_llms(cfg, mode, truth, ticket_truth))


def cmd_run(a) -> None:
    """Process every new commit since the last run and add rows to today's change log file."""
    cfg = load_config(a.config)
    st = _load_state(Path(a.state))
    runner = _runner(a, cfg)
    if st["models"]:
        runner.load_state(st["models"])
    events = read_events(Path(a.repo), st["last_sha"])
    if a.limit:
        events = events[: a.limit]
    if not events:
        print("no new changes")
        return
    world = World.build(events, read_jsonl(Path(a.tickets)), Masker(resolve_salt(cfg)))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = out / f"changes-{day}.csv"
    new_file = not path.exists()
    with path.open("a", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=CSV_COLS)
        if new_file:
            wr.writeheader()
        for i, e in enumerate(world.events):
            row = runner.process(world, i)
            p = runner.take_pending()
            if p is not None:
                st["pending"][e["event_id"]] = {"event": e, "p": p, "row": {k: row.get(k) for k in ("kind", "ticket", "kind_alone", "ticket_alone", "escalated")}}
            sure = row.get("kind_alone") and row.get("ticket_alone") and not row["escalated"]
            wr.writerow({"event_id": e["event_id"], "when": e["ts"], "service": e["service"], "file": e["file"],
                         "what_changed": row["summary"], "kind": row["kind"], "ticket_guess": row["ticket"],
                         "other_guesses": " ".join(x for x in row.get("ticket_top3", [])[1:]), "sure": "yes" if sure else "no",
                         "your_ticket": "", "your_kind": ""})
    st["last_sha"] = events[-1]["sha"]
    st["models"] = runner.state()
    _save_state(Path(a.state), st)
    print(f"added {len(events)} changes to {path}. Fill in your_ticket (a ticket id or 'none'), then run `smchain learn`.")


def cmd_learn(a) -> None:
    """Read every labelled row in the change log and let the classic models learn from it."""
    cfg = load_config(a.config)
    st = _load_state(Path(a.state))
    runner = Runner("classic", cfg)
    if st["models"]:
        runner.load_state(st["models"])
    n = 0
    for path in sorted(Path(a.out).glob("changes-*.csv")):
        with path.open() as fh:
            for r in csv.DictReader(fh):
                eid, ticket = r["event_id"], (r.get("your_ticket") or "").strip()
                if not ticket or eid in st["learned"] or eid not in st["pending"]:
                    continue
                kind = (r.get("your_kind") or "").strip() or r["kind"]
                if kind not in KIND_IDS:
                    print(f"skipping {eid}: unknown kind '{kind}'")
                    continue
                item = st["pending"].pop(eid)
                runner.learn_from(item["event"], item["p"], {"kind": kind, "ticket": ticket.upper() if ticket != NONE_TICKET else ticket}, item["row"])
                st["learned"].add(eid)
                n += 1
    st["models"] = runner.state()
    _save_state(Path(a.state), st)
    print(f"learned from {n} labelled changes ({len(st['learned'])} so far, {len(st['pending'])} waiting for a label)")


def cmd_autolabel(a) -> None:
    """Demo only: play the person, filling your_ticket from the generator's answer key."""
    truth = {t["event_id"]: t for t in read_jsonl(Path(a.data) / "truth.jsonl")}
    for path in sorted(Path(a.out).glob("changes-*.csv")):
        rows = list(csv.DictReader(path.open()))
        for r in rows:
            if not r["your_ticket"] and r["event_id"] in truth:
                r["your_ticket"] = truth[r["event_id"]]["ticket"]
                if truth[r["event_id"]]["kind"] != r["kind"]:
                    r["your_kind"] = truth[r["event_id"]]["kind"]
        with path.open("w", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=CSV_COLS)
            wr.writeheader()
            wr.writerows(rows)
    print("filled in your_ticket from the answer key")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="smchain", description="A small-model chain for a learning change log.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    cfg_default = str(ROOT / "config" / "chain.yaml") if (ROOT / "config" / "chain.yaml").exists() else "config/chain.yaml"

    g = sub.add_parser("generate", help="make the synthetic config repo and tickets")
    g.add_argument("--out", default="data")
    g.add_argument("--events", type=int, default=600)
    g.add_argument("--seed", type=int, default=7)
    g.set_defaults(fn=cmd_generate)

    b = sub.add_parser("bench", help="run classic, chain and large on the same changes and compare")
    b.add_argument("--config", default=cfg_default)
    b.add_argument("--data", default="data")
    b.add_argument("--out", default="results/latest")
    b.add_argument("--mode", choices=["sim", "real"], help="override the config's mode")
    b.add_argument("--modes", help="comma list of classic,chain,large")
    b.add_argument("--limit", type=int, help="only the first N changes (keeps a real run cheap)")
    b.add_argument("--no-sweep", action="store_true")
    b.add_argument("--trace", help="write every model call (prompt, answer, tokens, seconds) to this JSON lines file")
    b.set_defaults(fn=cmd_bench)

    d = sub.add_parser("demo", help="generate, benchmark with simulated models, build the page. No GPU or key needed")
    d.add_argument("--config", default=cfg_default)
    d.add_argument("--data", default="data")
    d.add_argument("--out", default="results/latest")
    d.add_argument("--page", default="results/latest/demo.html")
    d.set_defaults(fn=cmd_demo)

    p = sub.add_parser("page", help="build the static results page from a metrics.json")
    p.add_argument("--results", default="results/latest")
    p.add_argument("--out", default="results/latest/page.html")
    p.set_defaults(fn=cmd_page)

    for name, fn, hlp in (("run", cmd_run, "process new commits and append them to today's change log CSV"),
                          ("learn", cmd_learn, "learn from the ticket numbers people typed into the change log")):
        r = sub.add_parser(name, help=hlp)
        r.add_argument("--config", default=cfg_default)
        r.add_argument("--repo", default="data/infra-config")
        r.add_argument("--tickets", default="data/tickets.jsonl")
        r.add_argument("--state", default="changelog/.state.pkl")
        r.add_argument("--out", default="changelog")
        r.add_argument("--limit", type=int)
        r.add_argument("--no-llm", action="store_true", help="classic models and rules only")
        r.set_defaults(fn=fn)

    al = sub.add_parser("autolabel", help="demo only: fill your_ticket from the answer key")
    al.add_argument("--data", default="data")
    al.add_argument("--out", default="changelog")
    al.set_defaults(fn=cmd_autolabel)

    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
