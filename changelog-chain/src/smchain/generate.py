"""Make a synthetic config repo history and a ticket queue.

The output looks like what a platform team really has: a git repo of YAML config files where
each commit changes something, and a list of change tickets written by people, some precise,
some vague. Ground truth (which kind each change is, which ticket it belongs to) is written to a
separate file that only the "human labeller" in the benchmark reads.

Nothing here is real. Services, people handles, domains and addresses are all invented.
"""

from __future__ import annotations

import json
import random
import string
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .catalog import KIND_IDS, KINDS, NONE_TICKET, SERVICES

START = datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc)
FLAGS = ["new_checkout", "fast_search", "bulk_export", "smart_retry", "beta_ui", "async_writes", "edge_cache", "lazy_images"]
HANDLES = [f"dev-{i:02d}" for i in range(1, 15)] + [f"sre-{i:02d}" for i in range(1, 7)] + [f"contractor-{i:02d}" for i in range(1, 5)]
CIDR_BLOCKS = ["203.0.113", "198.51.100", "192.0.2"]
VAGUE_MSGS = ["update config", "tweak", "wip", "per request", "adjust settings", "config change", "small fix", "follow-up"]
HOTFIX_MSGS = ["hotfix during incident", "quick fix", "revert later", "emergency tweak", "temp change"]
EVENTS_WORDS = ["sale weekend", "product launch", "month-end close", "marketing push", "partner onboarding"]


@dataclass
class Plan:
    """One intended piece of work: a ticket (or none) and the 1-3 commits it causes."""

    kind: str
    service: str
    ticket_id: str
    difficulty: str
    changes: list[dict] = field(default_factory=list)  # each: file, muts[(key, value)], msg
    times: list[datetime] = field(default_factory=list)


def _token(rng: random.Random, n: int = 28) -> str:
    return "tok_" + "".join(rng.choice(string.ascii_letters + string.digits) for _ in range(n))


def _password(rng: random.Random) -> str:
    return "".join(rng.choice(string.ascii_letters + string.digits + "#%+") for _ in range(20))


def _initial_state(rng: random.Random) -> dict:
    state: dict = {}
    for i, svc in enumerate(SERVICES):
        state[svc] = {
            "deploy.yaml": {
                "image": f"registry.example.com/{svc}:1.{rng.randint(2, 20)}.{rng.randint(0, 9)}",
                "replicas": rng.randint(2, 6),
                "resources": {"cpu": f"{rng.choice([250, 500, 750, 1000])}m", "memory": f"{rng.choice([256, 512, 1024])}Mi"},
                "timeouts": {"request_ms": rng.choice([2000, 3000, 5000]), "connect_ms": rng.choice([500, 1000]), "retries": rng.randint(1, 3)},
            },
            "flags.yaml": {"flags": {f: rng.random() < 0.3 for f in rng.sample(FLAGS, 3)}, "rollout": {}},
            "access.yaml": {"role_bindings": {"readers": [f"{h}@example.com" for h in rng.sample(HANDLES, 3)],
                                              "operators": [f"{h}@example.com" for h in rng.sample(HANDLES, 2)]}},
            "network.yaml": {"ingress": {"allowed_cidrs": [f"10.{i}.0.0/16"], "ports": [443]}},
            "secrets.yaml": {"api_token": _token(rng), "db_password": _password(rng)},
            "alerts.yaml": {"thresholds": {"error_rate_pct": rng.choice([1.0, 2.0, 2.5]), "latency_p99_ms": rng.choice([500, 800, 1200])}},
            "dns.yaml": {"records": {"api": {"target": f"lb-{rng.randint(1, 4)}.example.net", "ttl": rng.choice([300, 600])}}},
            "tls.yaml": {"certificate": {"issuer": "Example Internal CA R2", "not_after": f"2026-{rng.randint(3, 12):02d}-{rng.randint(1, 28):02d}"}},
        }
        state[svc]["flags.yaml"]["rollout"] = {}
    return state


def _get(d: dict, key: str):
    for part in key.split("."):
        d = d[part]
    return d


def _set(d: dict, key: str, value) -> None:
    parts = key.split(".")
    for part in parts[:-1]:
        d = d.setdefault(part, {})
    d[parts[-1]] = value


def _fmt(v) -> str:
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def _mutations(rng: random.Random, kind: str, svc: str, st: dict) -> list[tuple[str, list[tuple[str, object]], dict]]:
    """Return a list of (file, [(key, new_value)], facts) commits for one plan of this kind."""
    s = st[svc]
    out = []
    if kind == "scaling":
        choice = rng.random()
        if choice < 0.5:
            old = s["deploy.yaml"]["replicas"]
            new = max(1, min(16, old + rng.choice([-2, -1, 1, 2, 3, 4])))
            if new == old:
                new = old + 1
            out.append(("deploy.yaml", [("replicas", new)], {"leaf": "replicas", "value": str(new)}))
        else:
            cpu = int(s["deploy.yaml"]["resources"]["cpu"][:-1])
            new_cpu = f"{min(4000, cpu + rng.choice([250, 500, 1000]))}m"
            mem = int(s["deploy.yaml"]["resources"]["memory"][:-2])
            new_mem = f"{min(8192, mem * 2)}Mi"
            out.append(("deploy.yaml", [("resources.cpu", new_cpu)], {"leaf": "cpu", "value": new_cpu}))
            if rng.random() < 0.6:  # often memory follows in a second commit
                out.append(("deploy.yaml", [("resources.memory", new_mem)], {"leaf": "memory", "value": new_mem}))
    elif kind == "version_bump":
        repo, tag = s["deploy.yaml"]["image"].rsplit(":", 1)
        major, minor, patch = (int(x) for x in tag.split("."))
        tag = f"{major}.{minor}.{patch + 1}" if rng.random() < 0.6 else f"{major}.{minor + 1}.0"
        out.append(("deploy.yaml", [("image", f"{repo}:{tag}")], {"leaf": "image", "value": tag}))
    elif kind == "timeout_tuning":
        key = rng.choice(["timeouts.request_ms", "timeouts.connect_ms", "timeouts.retries"])
        old = _get(s["deploy.yaml"], key)
        if key.endswith("retries"):
            new = max(0, min(5, old + rng.choice([-1, 1, 2])))
            new = new if new != old else old + 1
        else:
            new = int(old * rng.choice([0.5, 1.5, 2])) // 100 * 100 or 100
        out.append(("deploy.yaml", [(key, new)], {"leaf": key.split(".")[-1], "value": str(new)}))
    elif kind == "feature_flag":
        flags = s["flags.yaml"]["flags"]
        flag = rng.choice(list(flags))
        if rng.random() < 0.55:
            out.append(("flags.yaml", [(f"flags.{flag}", not flags[flag])], {"leaf": flag, "value": _fmt(not flags[flag]), "flag": flag}))
        else:  # gradual rollout, one ticket, 2-3 commits
            steps = rng.choice([[10, 50, 100], [25, 100], [5, 25, 50]])
            for p in steps:
                out.append(("flags.yaml", [(f"rollout.{flag}_percent", p)], {"leaf": f"{flag}_percent", "value": f"{p}", "flag": flag}))
    elif kind == "access_change":
        group = rng.choice(["readers", "operators"])
        members = list(s["access.yaml"]["role_bindings"][group])
        outsiders = [f"{h}@example.com" for h in HANDLES if f"{h}@example.com" not in members]
        if rng.random() < 0.65 or len(members) <= 1:
            who = rng.choice(outsiders)
            members = members + [who]
            verb = "grant"
        else:
            who = rng.choice(members)
            members = [m for m in members if m != who]
            verb = "remove"
        out.append(("access.yaml", [(f"role_bindings.{group}", members)], {"leaf": group, "value": who, "verb": verb}))
    elif kind == "network_rule":
        if rng.random() < 0.7:
            cidrs = list(s["network.yaml"]["ingress"]["allowed_cidrs"])
            new = f"{rng.choice(CIDR_BLOCKS)}.{rng.choice([0, 32, 64, 128])}/{rng.choice([26, 27, 28])}"
            out.append(("network.yaml", [("ingress.allowed_cidrs", cidrs + [new])], {"leaf": "allowed_cidrs", "value": new}))
        else:
            ports = list(s["network.yaml"]["ingress"]["ports"])
            new = rng.choice([8443, 9090, 8080, 6443])
            out.append(("network.yaml", [("ingress.ports", ports + [new])], {"leaf": "ports", "value": str(new)}))
    elif kind == "secret_rotation":
        key = rng.choice(["api_token", "db_password"])
        new = _token(rng) if key == "api_token" else _password(rng)
        out.append(("secrets.yaml", [(key, new)], {"leaf": key, "value": new, "secret": True}))
    elif kind == "alert_threshold":
        key = rng.choice(["thresholds.error_rate_pct", "thresholds.latency_p99_ms"])
        old = _get(s["alerts.yaml"], key)
        new = round(old * rng.choice([0.5, 1.5, 2.0]), 1) if key.endswith("pct") else int(old * rng.choice([0.5, 1.5, 2])) // 50 * 50
        out.append(("alerts.yaml", [(key, new)], {"leaf": key.split(".")[-1], "value": str(new)}))
    elif kind == "dns_record":
        if rng.random() < 0.6:
            new = f"lb-{rng.randint(1, 9)}.example.net"
            out.append(("dns.yaml", [("records.api.target", new)], {"leaf": "target", "value": new}))
        else:
            new = rng.choice([60, 120, 900, 3600])
            out.append(("dns.yaml", [("records.api.ttl", new)], {"leaf": "ttl", "value": str(new)}))
    elif kind == "cert_renewal":
        y = rng.choice([2027, 2028])
        new = f"{y}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
        muts = [("certificate.not_after", new)]
        if rng.random() < 0.3:
            muts.append(("certificate.issuer", "Example Public CA E1"))
        out.append(("tls.yaml", muts, {"leaf": "not_after", "value": new}))
    return out


def _ref(rng: random.Random, svc: str, difficulty: str) -> str:
    if difficulty == "easy":
        return svc
    if difficulty == "medium":
        return svc if rng.random() < 0.5 else rng.choice(SERVICES[svc])
    return rng.choice(SERVICES[svc])


def _ticket_text(rng: random.Random, kind: str, svc: str, difficulty: str, facts: list[dict]) -> tuple[str, str, bool]:
    """Write a ticket the way a person would. Returns (title, body, mentions_value)."""
    ref = _ref(rng, svc, difficulty)
    f = facts[-1]
    v, leaf = f["value"], f["leaf"]
    occasion = rng.choice(EVENTS_WORDS)
    easy = difficulty == "easy"
    hard = difficulty == "hard"
    if kind == "scaling":
        if easy:
            return (f"Set {svc} {leaf} to {v}", f"Please change {leaf} on {svc} to {v} before the {occasion}.", True)
        if hard:
            return (f"Slow pages around lunchtime", f"Customers say pages hang at peak. Can the {ref} get more headroom?", False)
        return (f"More capacity for {ref}", f"We expect more traffic for the {occasion}. Scale up {ref} a bit.", False)
    if kind == "version_bump":
        if easy:
            return (f"Deploy {svc} {v}", f"Release {v} of {svc} is approved. Roll it out.", True)
        if hard:
            return ("Ship the fix for the export bug", f"The fix for the export issue is merged in the {ref}, please release it.", False)
        return (f"New release for {ref}", f"Upgrade {ref} to the latest patch release.", rng.random() < 0.3)
    if kind == "timeout_tuning":
        if easy:
            return (f"{svc}: set {leaf} to {v}", f"Change {leaf} for {svc} to {v}.", True)
        if hard:
            return ("Calls failing under load", f"Upstream calls from the {ref} give up too soon when things are busy.", False)
        return (f"Tune timeouts on {ref}", f"Requests from {ref} time out during the {occasion}. Loosen the limits.", False)
    if kind == "feature_flag":
        flag = f["flag"]
        pct = "_percent" in leaf
        if easy:
            if pct:
                return (f"Roll out {flag} on {svc}", f"Ramp {flag} on {svc} in steps up to {v} percent.", True)
            return (f"Turn {'on' if v == 'true' else 'off'} {flag} for {svc}", f"Set flag {flag} to {v} on {svc}.", True)
        if hard:
            return ("Let more people try the new screens", f"Product wants the new experience on the {ref} for more users.", False)
        return (f"{flag.replace('_', ' ')} on {ref}", f"Please {'enable' if v != 'false' else 'disable'} the {flag.replace('_', ' ')} feature on {ref}.", False)
    if kind == "access_change":
        who, verb = v, f["verb"]
        if easy:
            return (f"{verb.title()} {leaf} access on {svc}", f"{verb.title()} {who} {'to' if verb == 'grant' else 'from'} {leaf} on {svc}.", True)
        if hard:
            return ("Access for the new contractor" if verb == "grant" else "Offboarding",
                    f"Sort out access to the {ref} for {who}.", True)
        return (f"Access request: {ref}", f"{who} needs {'access to' if verb == 'grant' else 'access removed from'} {ref}.", True)
    if kind == "network_rule":
        if easy:
            return (f"Allow {v} to {svc}", f"Add {v} to the {svc} ingress allow-list.", True)
        if hard:
            return ("Partner cannot reach us", f"Our new partner gets blocked when calling the {ref}. Their range is in the attached sheet.", False)
        return (f"Open up {ref} for a partner", f"Let the partner network through to {ref}.", rng.random() < 0.4)
    if kind == "secret_rotation":
        leak = rng.random() < 0.15  # people sometimes paste the secret into the ticket
        body = f"Quarterly rotation of the {leaf.replace('_', ' ')} for {ref}."
        if leak:
            body += f" New value is {v}"
        if easy:
            return (f"Rotate {svc} {leaf}", body, leak)
        return (f"Credential rotation: {ref}", body if not hard else f"Security asked us to rotate the creds on the {ref}." + (f" New one: {v}" if leak else ""), leak)
    if kind == "alert_threshold":
        if easy:
            return (f"Change {svc} alert {leaf} to {v}", f"Set {leaf} alert threshold on {svc} to {v}.", True)
        if hard:
            return ("Too many pages at night", f"On-call keeps getting woken up by the {ref} alerts. Make them less noisy.", False)
        return (f"Alert tuning for {ref}", f"The {ref} alerts fire too often during the {occasion}.", False)
    if kind == "dns_record":
        if easy:
            return (f"Point {svc} api record {leaf} to {v}", f"Update the DNS {leaf} for {svc} api to {v}.", True)
        if hard:
            return ("Move traffic to the new load balancer", f"Switch the {ref} over to the new balancer.", False)
        return (f"DNS change for {ref}", f"Update the record for {ref} as part of the {occasion}.", False)
    if kind == "cert_renewal":
        if easy:
            return (f"Renew {svc} TLS certificate", f"The {svc} certificate expires soon, renew it until {v}.", True)
        return (f"Certificate expiring: {ref}", f"Browser warnings are coming for the {ref}. Renew the cert.", False)
    raise ValueError(kind)


NOISE_TITLES = [
    ("Question about {ref} logs", "Where do the {ref} logs go after 30 days?"),
    ("Investigate {ref} errors", "Seeing some 5xx from the {ref} last night, can someone look?"),
    ("Cost review for {ref}", "Finance asked why the {ref} costs went up."),
    ("Docs for {ref}", "Please write down how to restart the {ref}."),
    ("Plan the {ref} migration", "Let's plan moving the {ref} to the new cluster next quarter."),
]


def generate(out_dir: Path, n_events: int = 600, seed: int = 7) -> dict:
    """Write tickets.jsonl, truth.jsonl and commits.jsonl to out_dir. Returns a small summary."""
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    state = _initial_state(rng)
    weights = [KINDS[k][1] for k in KIND_IDS]
    plans: list[Plan] = []
    tickets: list[dict] = []
    t = START
    next_id = 1001
    n = 0
    while n < n_events:
        kind = rng.choices(KIND_IDS, weights)[0]
        svc = rng.choice(list(SERVICES))
        no_ticket = rng.random() < 0.12
        difficulty = rng.choices(["easy", "medium", "hard"], [0.40, 0.35, 0.25])[0]
        commits = _mutations(rng, kind, svc, state)
        t += timedelta(hours=rng.uniform(2, 14))
        ticket_id = NONE_TICKET if no_ticket else f"CHG-{next_id}"
        plan = Plan(kind, svc, ticket_id, difficulty)
        ct = t
        facts = []
        for file, muts, fact in commits:
            for key, value in muts:
                _set(state[svc][file], key, value)
            plan.changes.append({"file": file, "muts": muts, "fact": fact})
            plan.times.append(ct)
            facts.append(fact)
            ct += timedelta(hours=rng.uniform(6, 60))
        plans.append(plan)
        n += len(commits)
        if not no_ticket:
            next_id += 1
            title, body, mentions = _ticket_text(rng, kind, svc, difficulty, facts)
            title, body = title.replace("the the ", "the "), body.replace("the the ", "the ")
            created = plan.times[0] - timedelta(hours=rng.uniform(4, 120))
            closed = plan.times[-1] + timedelta(hours=rng.uniform(6, 96))
            tickets.append({"id": ticket_id, "title": title, "body": body,
                            "opened": created.isoformat(), "closed": closed.isoformat(),
                            "_truth": {"service": svc, "kind": kind, "difficulty": difficulty,
                                       "leaf": facts[-1]["leaf"] if mentions else None,
                                       "value": facts[-1]["value"] if mentions else None}})
        if rng.random() < 0.3:  # tickets that never produce a config change
            title, body = rng.choice(NOISE_TITLES)
            ref = rng.choice(SERVICES[svc] + [svc])
            opened = t - timedelta(hours=rng.uniform(0, 72))
            tickets.append({"id": f"CHG-{next_id}", "title": title.format(ref=ref), "body": body.format(ref=ref).replace("the the ", "the "),
                            "opened": opened.isoformat(), "closed": (opened + timedelta(days=rng.uniform(3, 20))).isoformat(),
                            "_truth": {"service": svc, "kind": None, "difficulty": "noise", "leaf": None, "value": None}})
            next_id += 1

    # flatten plans into commits, in time order, replaying state from the start so each commit
    # carries the full file contents before and after
    state = _initial_state(random.Random(seed))
    flat = []
    for p in plans:
        for ch, ts in zip(p.changes, p.times):
            flat.append((ts, p, ch))
    flat.sort(key=lambda x: x[0])
    commits_out, truth_out = [], []
    by_ticket: dict[str, int] = {}
    for i, (ts, p, ch) in enumerate(flat, start=1):
        eid = f"evt-{i:05d}"
        before = json.loads(json.dumps(state[p.service][ch["file"]]))
        for key, value in ch["muts"]:
            _set(state[p.service][ch["file"]], key, value)
        after = json.loads(json.dumps(state[p.service][ch["file"]]))
        author = rng.choice(HANDLES)
        if p.ticket_id == NONE_TICKET:
            msg = rng.choice(HOTFIX_MSGS)
        else:
            r = rng.random()
            if r < 0.15:
                ref_id = p.ticket_id if rng.random() > 0.1 else f"CHG-{int(p.ticket_id[4:]) + rng.choice([-1, 1])}"
                msg = f"{ref_id}: {ch['fact']['leaf']} change"
            elif r < 0.55:
                msg = rng.choice(VAGUE_MSGS)
            else:
                msg = f"{p.service}: update {ch['fact']['leaf'].replace('_', ' ')}"
        by_ticket[p.ticket_id] = by_ticket.get(p.ticket_id, 0) + 1
        commits_out.append({"event_id": eid, "ts": ts.isoformat(), "author": author, "message": msg,
                            "path": f"services/{p.service}/{ch['file']}", "before": before, "after": after})
        truth_out.append({"event_id": eid, "kind": p.kind, "ticket": p.ticket_id, "service": p.service,
                          "difficulty": p.difficulty if p.ticket_id != NONE_TICKET else "no_ticket",
                          "secret": bool(ch["fact"].get("secret")), "rollout_step": by_ticket[p.ticket_id]})

    public_tickets = [{k: v for k, v in tk.items() if k != "_truth"} for tk in tickets]
    _write_jsonl(out_dir / "commits.jsonl", commits_out)
    _write_jsonl(out_dir / "tickets.jsonl", public_tickets)
    _write_jsonl(out_dir / "truth.jsonl", truth_out)
    _write_jsonl(out_dir / "ticket_truth.jsonl", [{"id": tk["id"], **tk["_truth"]} for tk in tickets])
    return {"events": len(commits_out), "tickets": len(tickets), "no_ticket": sum(1 for x in truth_out if x["ticket"] == NONE_TICKET)}


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r, sort_keys=True) + "\n")


def read_jsonl(path: Path) -> list[dict]:
    with Path(path).open() as fh:
        return [json.loads(line) for line in fh if line.strip()]
