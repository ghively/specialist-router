"""Run the same stream of changes through classic, chain and large, and measure all three.

The protocol is "predict, then learn" (prequential): each change is handled with only what the
models learned from earlier changes, then the right answer is revealed, as if a person typed the
ticket number into the change log. The large-model baseline does not learn; it gets the full
ticket list and the service catalog on every call instead.
"""

from __future__ import annotations

import json
import statistics
import time
from pathlib import Path

import yaml

from .catalog import KIND_IDS, KINDS
from .chain import MODES, Runner, World
from .generate import generate, read_jsonl
from .gitsource import build_repo, read_events
from .llm import make_llm
from .mask import DEMO_SALT, Masker, leak_check

RARE = {"dns_record", "cert_renewal"}
WINDOW = 50


def load_config(path: str | Path) -> dict:
    cfg = yaml.safe_load(Path(path).read_text())
    sim_path = Path(path).parent / "sim.yaml"
    if not sim_path.exists():  # fall back to the repository's own sim.yaml
        sim_path = Path(__file__).resolve().parents[2] / "config" / "sim.yaml"
    if sim_path.exists():
        cfg["sim"] = yaml.safe_load(sim_path.read_text())
    return cfg


def prepare_data(data_dir: Path, n_events: int, seed: int) -> tuple[list[dict], list[dict], dict, dict]:
    data_dir = Path(data_dir)
    if not (data_dir / "commits.jsonl").exists():
        generate(data_dir, n_events, seed)
    repo = build_repo(data_dir, data_dir / "infra-config")
    events = read_events(repo)
    tickets = read_jsonl(data_dir / "tickets.jsonl")
    truth = {t["event_id"]: t for t in read_jsonl(data_dir / "truth.jsonl")}
    ticket_truth = {t["id"]: t for t in read_jsonl(data_dir / "ticket_truth.jsonl")}
    events = [e for e in events if e["event_id"] in truth]
    return events, tickets, truth, ticket_truth


def build_llms(cfg: dict, mode: str, truth: dict, ticket_truth: dict) -> dict:
    run_mode = cfg.get("mode", "sim")
    seed = cfg.get("data", {}).get("seed", 7)
    if mode == "classic":
        return {}
    llms = {role: make_llm(spec, mode=run_mode, sim_profiles=cfg.get("sim"), truth=truth, ticket_truth=ticket_truth, seed=seed)
            for role, spec in cfg["models"].items()}
    if cfg.get("_trace"):
        from .llm import TraceLLM
        llms = {role: TraceLLM(llm, cfg["_trace"], mode, role) for role, llm in llms.items()}
    return llms


def run_mode(mode: str, cfg: dict, world: World, truth: dict, ticket_truth: dict, limit: int | None = None,
             progress: bool = False) -> list[dict]:
    runner = Runner(mode, cfg, build_llms(cfg, mode, truth, ticket_truth))
    rows = []
    n = len(world.events) if limit is None else min(limit, len(world.events))
    t0 = time.time()
    for i in range(n):
        row = runner.process(world, i)
        t = truth[row["event_id"]]
        row["truth"] = {"kind": t["kind"], "ticket": t["ticket"], "difficulty": t["difficulty"]}
        runner.learn(world, i, t, row)
        rows.append(row)
        if progress and (i + 1) % 50 == 0:
            print(f"  {mode}: {i + 1}/{n} changes ({time.time() - t0:.0f}s)", flush=True)
    rows_gate = {k: v for k, v in runner.gate.reached_at.items()}
    if rows:
        rows[-1]["_gate"] = rows_gate
    return rows


def _rate(xs: list[bool]) -> float | None:
    return round(sum(xs) / len(xs), 4) if xs else None


def _cost(rows: list[dict], cfg: dict) -> dict:
    prices = cfg.get("prices", {})
    lc = cfg.get("local_compute", {"watts": 35, "usd_per_kwh": 0.15})
    tok = {"small_in": 0, "small_out": 0, "large_in": 0, "large_out": 0}
    small_s = large_s = 0.0
    usd_large = 0.0
    calls = {"small": 0, "large": 0}
    for r in rows:
        for s in r["steps"]:
            if s["tier"] in ("small", "large"):
                tok[f"{s['tier']}_in"] += s["in_tokens"]
                tok[f"{s['tier']}_out"] += s["out_tokens"]
                calls[s["tier"]] += 1
                if s["tier"] == "small":
                    small_s += s["seconds"]
                else:
                    large_s += s["seconds"]
                    p = prices.get(s["model"], {"input": 0, "output": 0})
                    usd_large += (s["in_tokens"] * p["input"] + s["out_tokens"] * p["output"]) / 1e6
    usd_local = small_s * lc["watts"] / 3600 / 1000 * lc["usd_per_kwh"]
    return {"tokens": tok, "calls": calls, "usd_large_api": round(usd_large, 4), "usd_local_power": round(usd_local, 5),
            "usd_total": round(usd_large + usd_local, 4), "small_seconds": round(small_s, 1), "large_seconds": round(large_s, 1)}


def _sure(r: dict) -> bool:
    return bool(r.get("kind_alone") and r.get("ticket_alone") and not r.get("escalated"))


def trust_estimate(rows: list[dict], bar: int) -> dict:
    """Per kind: how often it comes up, how often the chain is sure, how often a sure answer is right (from the warm
    half of the run), and the expected number of changes before it gets `bar` sure-and-right answers in a row."""
    out = {}
    n = len(rows)
    for k in KIND_IDS:
        mine = [r for r in rows if r["truth"]["kind"] == k]
        sure = [r for r in mine if _sure(r)]
        right = [r["kind"] == k and r["ticket"] == r["truth"]["ticket"] for r in sure]
        share, sure_rate, p = (len(mine) / n if n else 0), (len(sure) / len(mine) if mine else 0), _rate(right)
        need = None
        if p and sure_rate and share and len(sure) >= 5:
            trials = bar if p >= 1 else (1 - p ** bar) / ((1 - p) * p ** bar)
            need = round(trials / (share * sure_rate))
        out[k] = {"share": round(share, 4), "sure_rate": round(sure_rate, 4), "right_when_sure": p, "sure_rows": len(sure),
                  "expected_changes": need}
    return out


def metrics(rows: list[dict], cfg: dict) -> dict:
    n = len(rows)
    kind_ok = [r["kind"] == r["truth"]["kind"] for r in rows]
    tick_ok = [r["ticket"] == r["truth"]["ticket"] for r in rows]
    # In day-to-day use a ticket could be read when it arrives, so reading is also reported apart. The benchmark
    # itself reads inline, the first time a change needs the ticket, so the figures with reading are reported too.
    lat = [sum(s["seconds"] for s in r["steps"] if not s["name"].startswith("read ")) for r in rows]
    read_s = sum(s["seconds"] for r in rows for s in r["steps"] if s["name"].startswith("read "))
    full = [sum(s["seconds"] for s in r["steps"]) for r in rows]
    esc = [any(s["tier"] == "large" for s in r["steps"]) for r in rows]
    by_diff = {d: _rate([ok for ok, r in zip(tick_ok, rows) if r["truth"]["difficulty"] == d]) for d in ("easy", "medium", "hard", "no_ticket")}
    by_kind = {k: _rate([ok for ok, r in zip(kind_ok, rows) if r["truth"]["kind"] == k]) for k in KIND_IDS}
    cold = slice(0, min(100, n))
    warm = slice(n // 2, n)
    written = [r["summary"] for r in rows]
    leaks = sum(bool(leak_check(s)) for s in written)
    cost = _cost(rows, cfg)
    curve = []
    for a in range(0, n, WINDOW):
        part = rows[a:a + WINDOW]
        c = _cost(part, cfg)
        curve.append({"from": a + 1, "to": a + len(part),
                      "ticket_acc": _rate([r["ticket"] == r["truth"]["ticket"] for r in part]),
                      "kind_acc": _rate([r["kind"] == r["truth"]["kind"] for r in part]),
                      "escalation": _rate([any(s["tier"] == "large" for s in r["steps"]) for r in part]),
                      "usd_per_100": round(c["usd_total"] / len(part) * 100, 4)})
    gate = (rows[-1].get("_gate") or {}) if rows else {}
    return {
        "trust_estimate": trust_estimate(rows[n // 2:], cfg.get("chain", {}).get("trust_bar", 30)),
        "n": n,
        "kind_acc": _rate(kind_ok), "ticket_acc": _rate(tick_ok), "both_right": _rate([a and b for a, b in zip(kind_ok, tick_ok)]),
        "ticket_acc_by_difficulty": by_diff,
        "kind_acc_by_kind": by_kind,
        "rare_kind_acc": _rate([ok for ok, r in zip(kind_ok, rows) if r["truth"]["kind"] in RARE]),
        "cold_first_100": {"kind_acc": _rate(kind_ok[cold]), "ticket_acc": _rate(tick_ok[cold]), "escalation": _rate(esc[cold])},
        "warm_second_half": {"kind_acc": _rate(kind_ok[warm]), "ticket_acc": _rate(tick_ok[warm]), "escalation": _rate(esc[warm])},
        "summary_passes_checks": _rate([r["summary_ok"] for r in rows]),
        "summary_written_by": {k: sum(1 for r in rows if r["summary_by"] == k) for k in ("small", "large", "template")},
        "leaks_in_written_rows": leaks,
        "writes_blocked_by_leak_check": sum(1 for r in rows if r.get("blocked_write")),
        "escalation_rate": _rate(esc),
        "acted_alone_and_right": _rate([r.get("kind_alone") and r.get("ticket_alone") and k and t for r, k, t in zip(rows, kind_ok, tick_ok)]),
        "right_when_sure": _rate([k and t for r, k, t in zip(rows, kind_ok, tick_ok)
                                  if r.get("kind_alone") and r.get("ticket_alone") and not r.get("escalated")]),
        "latency_s": {"p50": round(statistics.median(lat), 2) if lat else None,
                      "p95": round(sorted(lat)[int(0.95 * (n - 1))], 2) if lat else None,
                      "total": round(sum(lat), 1), "ticket_reading_total": round(read_s, 1),
                      "p50_with_reading": round(statistics.median(full), 2) if full else None,
                      "p95_with_reading": round(sorted(full)[int(0.95 * (n - 1))], 2) if full else None,
                      "mean_with_reading": round(sum(full) / n, 2) if full else None},
        "sure_rows": sum(map(_sure, rows)),
        "cost": cost,
        "usd_per_1000_changes": round(cost["usd_total"] / n * 1000, 3) if n else None,
        "trust_gate_reached_at": gate,
        "curve": curve,
    }


LOSE_LABEL = {"easy": "Ticket, easy changes", "medium": "Ticket, medium changes", "hard": "Ticket, hard changes",
              "no_ticket": "Changes that have no ticket"}


def where_chain_loses(m: dict) -> list[dict]:
    """Every place the chain does worse than the single large model, biggest gap first."""
    c, l = m.get("chain"), m.get("large")
    if not c or not l:
        return []
    out = []

    def cmp(label, a, b, unit="pts", higher_is_better=True, scale=100):
        if a is None or b is None:
            return
        gap = (b - a) if higher_is_better else (a - b)
        if gap > (0.01 if scale == 100 else 0):
            out.append({"where": label, "chain": round(a * scale, 1) if scale == 100 else a,
                        "large": round(b * scale, 1) if scale == 100 else b, "gap": round(gap * scale, 1) if scale == 100 else round(gap, 2), "unit": unit})

    cmp("Ticket, overall", c["ticket_acc"], l["ticket_acc"])
    cmp("Kind, overall", c["kind_acc"], l["kind_acc"])
    for d in ("easy", "medium", "hard", "no_ticket"):
        cmp(LOSE_LABEL[d], c["ticket_acc_by_difficulty"][d], l["ticket_acc_by_difficulty"][d])
    cmp("Ticket, first 100 changes (cold start)", c["cold_first_100"]["ticket_acc"], l["cold_first_100"]["ticket_acc"])
    cmp("Kind, first 100 changes (cold start)", c["cold_first_100"]["kind_acc"], l["cold_first_100"]["kind_acc"])
    cmp("Kind, rare kinds (DNS, certificates)", c["rare_kind_acc"], l["rare_kind_acc"])
    cmp("Sentence passes every check", c["summary_passes_checks"], l["summary_passes_checks"])
    for label, key in (("Slowest 5% of changes (seconds, ticket reading counted)", "p95_with_reading"),
                       ("Slowest 5% of changes (seconds, ticket reading not counted)", "p95"),
                       ("Typical change (seconds, ticket reading counted)", "p50_with_reading"),
                       ("Typical change (seconds, ticket reading not counted)", "p50")):
        cmp(label, c["latency_s"].get(key), l["latency_s"].get(key), unit="s", higher_is_better=False, scale=1)
    cmp("Cost per 1,000 changes (USD)", c["usd_per_1000_changes"], l["usd_per_1000_changes"], unit="$", higher_is_better=False, scale=1)
    return sorted(out, key=lambda x: -x["gap"] if x["unit"] == "pts" else 0)


def alpha_sweep(cfg: dict, world: World, truth: dict, ticket_truth: dict, alphas=(0.02, 0.05, 0.1, 0.2, 0.3)) -> list[dict]:
    out = []
    for a in alphas:
        c = json.loads(json.dumps(cfg))
        c["chain"]["alpha_kind"] = c["chain"]["alpha_ticket"] = a
        rows = run_mode("chain", c, world, truth, ticket_truth)
        m = metrics(rows, c)
        out.append({"alpha": a, "ticket_acc": m["ticket_acc"], "kind_acc": m["kind_acc"], "escalation": m["escalation_rate"],
                    "right_when_sure": m["right_when_sure"], "usd_per_1000": m["usd_per_1000_changes"],
                    "kinds_trusted": sum(v is not None for v in (m.get("trust_gate_reached_at") or {}).values())})
    return out


def run_bench(cfg: dict, data_dir: Path, out_dir: Path, modes=MODES, limit: int | None = None, sweep: bool | None = None,
              progress: bool = True) -> dict:
    d = cfg.get("data", {})
    events, tickets, truth, ticket_truth = prepare_data(data_dir, d.get("events", 600), d.get("seed", 7))
    # The benchmark only reads synthetic data and the committed answers are keyed by the exact prompts, so it
    # does not take the salt from the environment: a private one would change every pseudonym and break replay.
    world = World.build(events, tickets, Masker(cfg.get("mask_salt", DEMO_SALT)))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    results: dict = {"run": {"mode": cfg.get("mode", "sim"), "events": len(world.events) if limit is None else min(limit, len(world.events)),
                             "tickets": len(tickets), "models": {k: v.get("model") for k, v in cfg["models"].items()},
                             "when": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
                             "trust_bar": cfg.get("chain", {}).get("trust_bar", 30),
                             "stand_in": [k for k, v in cfg["models"].items() if v.get("backend") == "queue"],
                             "simulated": [k for k, v in cfg["models"].items()
                                           if cfg.get("mode", "sim") == "sim" or v.get("backend") == "sim"]}}
    for mode in modes:
        if progress:
            print(f"running {mode} ...", flush=True)
        rows = run_mode(mode, cfg, world, truth, ticket_truth, limit, progress)
        results[mode] = metrics(rows, cfg)
        with (out_dir / f"rows-{mode}.jsonl").open("w") as fh:
            for r in rows:
                fh.write(json.dumps({k: v for k, v in r.items() if k != "_gate"}) + "\n")
    results["chain_loses"] = where_chain_loses(results)
    if sweep if sweep is not None else cfg.get("mode", "sim") == "sim":
        if progress:
            print("sweeping alpha ...", flush=True)
        results["alpha_sweep"] = alpha_sweep(cfg, world, truth, ticket_truth)
    results["kinds"] = {k: KINDS[k][0] for k in KIND_IDS}
    (out_dir / "metrics.json").write_text(json.dumps(results, indent=1))
    from .report import write_report

    write_report(results, out_dir / "report.md")
    return results
