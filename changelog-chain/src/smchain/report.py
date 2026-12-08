"""Turn metrics.json into a plain report a reviewer can read in two minutes."""

from __future__ import annotations

from pathlib import Path


def pct(x) -> str:
    return "n/a" if x is None else f"{x * 100:.1f}%"


def usd(x) -> str:
    return "n/a" if x is None else (f"${x:,.2f}" if x >= 0.1 else f"${x:,.4f}")


def write_report(r: dict, path: Path) -> None:
    run = r["run"]
    sim = run["mode"] == "sim"
    modes = [m for m in ("classic", "chain", "large") if m in r]
    head = {"classic": "Classic only (no LLM)", "chain": "Small-model chain", "large": "One large model"}
    stand = [m for m in run.get("stand_in", []) if not sim]
    if "large" in stand:
        head["large"] += " (stand-in)"
    L = []
    L.append(f"# Results: {run['events']} config changes, {run['tickets']} tickets")
    L.append("")
    L.append(f"Run {run['when']}. Models: " + ", ".join(f"{k} = `{v}`" for k, v in run["models"].items()) + ".")
    L.append("")
    part = [m for m in run.get("simulated", []) if not sim]
    if part:
        real = [k for k in run["models"] if k not in part]
        real_txt = ", ".join("%s = `%s`" % (k, run["models"][k]) for k in real)
        L.append(f"> **Partly simulated.** Real models: {real_txt}. "
                 f"Simulated with the assumed error rates in `config/sim.yaml`: {', '.join(part)}. "
                 "Numbers that depend on a simulated model are a dry run, not a measurement.")
        L.append("")
    if stand:
        L.append(f"> **Large model: a large Claude model, answering without API calls.** Every {', '.join(stand)}-model prompt "
                 "was queued and answered by a large Claude model without the answer key, and the run replays those answers "
                 "from `stand-in/answers-*.jsonl`. Accuracy is measured. Cost is worked out: tokens are estimated as "
                 "characters / 4 plus 150 reasoning tokens per answer, priced at the published API rates in the config. "
                 "Large-model seconds use an assumed API speed (1.2 s per call, 3,000 prompt and 70 output tokens a second), "
                 "not a timer. The chain's own large-model calls are priced and timed by the same method. The exact model "
                 "ID and harness were not recorded, the prompts were answered in batches sharing one context rather than "
                 "as independent calls, and keeping the answer key out of reach was by instruction only. The small "
                 "models are real and ran on a 4-core CPU, timed.")
        L.append("")
    if sim:
        L.append("> **Simulated language models.** The classic models, checks, masking and escalation logic ran for real. "
                 "Every language-model answer came from `config/sim.yaml`, whose error rates are assumptions. Treat the "
                 "classic column as measured and the chain and large columns as a dry run of the method, not as evidence "
                 "about any real model. Run with `mode: real` for real numbers.")
        L.append("")
    rows = [
        ("Ticket picked right", lambda m: pct(m["ticket_acc"])),
        ("Kind named right", lambda m: pct(m["kind_acc"])),
        ("Both right", lambda m: pct(m["both_right"])),
        ("Ticket right, hard tickets", lambda m: pct(m["ticket_acc_by_difficulty"]["hard"])),
        ("Ticket right, changes with no ticket", lambda m: pct(m["ticket_acc_by_difficulty"]["no_ticket"])),
        ("Ticket right, first 100 (cold start)", lambda m: pct(m["cold_first_100"]["ticket_acc"])),
        ("Sentence passes every check", lambda m: pct(m["summary_passes_checks"])),
        ("Secrets or emails leaked into the log", lambda m: str(m["leaks_in_written_rows"])),
        ("Right when it said sure (no large model)", lambda m: pct(m.get("right_when_sure"))
         + (f" (of {m['sure_rows']})" if m.get("sure_rows") else "")),
        ("Changes that called the large model", lambda m: pct(m["escalation_rate"])),
        ("... in the second half", lambda m: pct(m["warm_second_half"]["escalation"])),
        ("Large-model calls", lambda m: str(m["cost"]["calls"]["large"])),
        ("Small-model calls", lambda m: str(m["cost"]["calls"]["small"])),
        ("Cost per 1,000 changes", lambda m: usd(m["usd_per_1000_changes"])),
    ]
    note = " (simulated)" if sim else " (partly simulated)" if part else " (large-model part assumed)" if stand else ""
    for label, key in (("Typical seconds per change, ticket reading not counted", "p50"),
                       ("Slowest 5%, seconds, ticket reading not counted", "p95"),
                       ("Typical seconds per change, ticket reading counted", "p50_with_reading"),
                       ("Slowest 5%, seconds, ticket reading counted", "p95_with_reading")):
        rows.append((label + note, lambda m, key=key: str(m["latency_s"].get(key, "n/a"))))
    L.append("| | " + " | ".join(head[m] for m in modes) + " |")
    L.append("|---|" + "---|" * len(modes))
    for label, f in rows:
        L.append(f"| {label} | " + " | ".join(f(r[m]) for m in modes) + " |")
    L.append("")
    L.append("## Where the small chain loses")
    L.append("")
    if r.get("chain_loses"):
        for x in r["chain_loses"]:
            if x["unit"] == "pts":
                L.append(f"- **{x['where']}:** chain {x['chain']}%, large {x['large']}% ({x['gap']} points behind).")
            elif x["unit"] == "$":
                L.append(f"- **{x['where']}:** chain {usd(x['chain'])}, large {usd(x['large'])}.")
            else:
                L.append(f"- **{x['where']}:** chain {x['chain']} s, large {x['large']} s.")
    else:
        L.append("- Nowhere in this run, which usually means the test is too easy. Make it harder before you believe it.")
    L.append("")
    if "chain" in r:
        L.append("## Learning over time (chain)")
        L.append("")
        L.append("| Changes | Ticket right | Called large model | Cost per 100 |")
        L.append("|---|---|---|---|")
        for c in r["chain"]["curve"]:
            L.append(f"| {c['from']}-{c['to']} | {pct(c['ticket_acc'])} | {pct(c['escalation'])} | {usd(c['usd_per_100'])} |")
        L.append("")
    if r.get("alpha_sweep"):
        L.append("## The one knob: how sure the classic model must be (alpha)")
        L.append("")
        L.append("Lower alpha means the classic model acts alone only when it is very sure, so the large model is called more.")
        L.append("")
        L.append("| alpha | Ticket right | Right when it said sure | Called large model | Kinds trusted | Cost per 1,000 |")
        L.append("|---|---|---|---|---|---|")
        for s in r["alpha_sweep"]:
            L.append(f"| {s['alpha']} | {pct(s['ticket_acc'])} | {pct(s.get('right_when_sure'))} | {pct(s['escalation'])} | "
                     f"{s.get('kinds_trusted', 'n/a')} of 10 | {usd(s['usd_per_1000'])} |")
        L.append("")
    if "chain" in r:
        gate = r["chain"].get("trust_gate_reached_at") or {}
        done = {k: v for k, v in gate.items() if v is not None}
        L.append(f"## Kinds that earned trust ({run.get('trust_bar', 30)} suggestions in a row approved without an edit)")
        L.append("")
        L.append("The run only counts this. Nothing skips review yet: that stage is a design, not built.")
        L.append("")
        if done:
            for k, v in sorted(done.items(), key=lambda x: x[1]):
                L.append(f"- {r['kinds'][k]}: after change {v + 1}")
        else:
            L.append("- None yet.")
        rest = [r["kinds"][k] for k, v in gate.items() if v is None]
        if rest:
            L.append(f"- Still needs a person: {', '.join(rest)}.")
        L.append("")
        est = r["chain"].get("trust_estimate") or {}
        if est:
            L.append("Estimated from the second half of the run: how often each kind's \"sure\" answer was right, and how "
                     "many changes it would take, on average, to string together the bar.")
            L.append("")
            L.append("| Kind | Share of changes | Chain was sure | Right when sure | Expected changes to earn trust |")
            L.append("|---|---|---|---|---|")
            for k, e in sorted(est.items(), key=lambda x: x[1]["expected_changes"] or 10**9):
                need = f"{e['expected_changes']:,}" if e["expected_changes"] else "too few sure answers to say"
                L.append(f"| {r['kinds'][k]} | {pct(e['share'])} | {pct(e['sure_rate'])} | {pct(e['right_when_sure'])} | {need} |")
            L.append("")
    Path(path).write_text("\n".join(L) + "\n")
