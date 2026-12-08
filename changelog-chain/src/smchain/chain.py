"""The chain itself, plus the two things it is measured against.

For each config change:

  1. rules   find the change (gitsource) and mask secrets and people (mask)
  2. classic name the kind and rank the open tickets (learner), with a conformal set each
  3. small   read each new ticket into fields, once (reader); write the change as a sentence (writer)
  4. checks  a sentence must name the service and every new value, invent no numbers, leak nothing;
             a ticket reading must be valid and its value must be in the ticket text
  5. large   only if a check fails, or a conformal set has more than one answer
  6. rules   last leak check before the row is written
  7. person  types the right ticket; every classic model learns from it in milliseconds

Three ways to run the same job, so they can be compared on the same changes:

  classic  steps 1, 2, 6, 7 only: no language model at all, template sentence
  chain    everything above
  large    one large model call per change does the whole job (the usual way)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .catalog import parse_ts, KIND_IDS, NONE_TICKET, kind_name
from .checks import check_summary, check_ticket_fields, parse_json
from .learner import KindModel, OnlineConformal, TicketRanker, TrustGate
from .mask import Masker, leak_check
from . import prompts as P

MODES = ("classic", "chain", "large")


@dataclass
class World:
    """The changes and tickets one run works through, already masked."""

    events: list[dict]                       # masked events, time order
    secrets: dict[str, list[str]]            # event_id -> raw secret values (only for the leak check)
    tickets: list[dict]                      # masked tickets
    _opened: list[tuple[datetime, datetime, dict]] = field(default_factory=list)

    @classmethod
    def build(cls, raw_events: list[dict], raw_tickets: list[dict], masker: Masker) -> "World":
        events, secrets = [], {}
        for e in raw_events:
            me, rep = masker.event(e)
            events.append(me)
            secrets[me["event_id"]] = rep["raw_secrets"]
        tickets = [masker.ticket(t) for t in raw_tickets]
        w = cls(events, secrets, tickets)
        w._opened = [(parse_ts(t["opened"]), parse_ts(t["closed"]), t) for t in tickets]
        return w

    def open_tickets(self, ts: str) -> list[dict]:
        t = parse_ts(ts)
        return [tk for o, c, tk in self._opened if o <= t <= c]


@dataclass
class Step:
    name: str
    model: str
    tier: str            # rules | classic | small | large
    in_tokens: int = 0
    out_tokens: int = 0
    seconds: float = 0.0
    ok: bool = True
    note: str = ""


class Runner:
    def __init__(self, mode: str, cfg: dict, llms: dict | None = None):
        assert mode in MODES
        self.mode, self.cfg = mode, cfg
        c = cfg.get("chain", {})
        self.kind_model = KindModel()
        self.ranker = TicketRanker()
        self.conf_kind = OnlineConformal(c.get("alpha_kind", 0.1), c.get("min_history", 30))
        self.conf_ticket = OnlineConformal(c.get("alpha_ticket", 0.1), c.get("min_history", 30))
        self.gate = TrustGate(c.get("trust_bar", 30))
        self.max_opts = c.get("max_ticket_options", 6)
        self.retry = c.get("retry_small_once", True)
        self.llms = llms or {}
        self.readings: dict[str, dict] = {}
        self._pending: dict | None = None

    # ------------------------------------------------------------------ helpers
    def _call(self, role: str, steps: list[Step], step_name: str, system: str, user: str, **kw):
        llm = self.llms[role]
        r = llm.complete(system, user, **kw)
        steps.append(Step(step_name, r.model, r.tier, r.in_tokens, r.out_tokens, r.seconds, r.error is None, r.error or ""))
        return r

    def _read_ticket(self, t: dict, steps: list[Step]) -> None:
        text = f"{t['title']} {t['body']}"
        for attempt, role in enumerate(["reader", "reader", "large"] if self.retry else ["reader", "large"]):
            r = self._call(role, steps, f"read {t['id']}" + (" (large)" if role == "large" else ""),
                           P.READ_SYSTEM, P.read_user(t), json_mode=True, schema=P.READ_SCHEMA, max_tokens=150,
                           task="read", meta={"ticket_id": t["id"], "key": t["id"], "attempt": attempt})
            res, clean = check_ticket_fields(parse_json(r.text), text)
            steps[-1].ok = res.ok
            steps[-1].note = "; ".join(res.failures + clean.get("notes", []))
            if res.ok:
                self.readings[t["id"]] = clean
                return
        self.readings[t["id"]] = {}

    def _write(self, e: dict, steps: list[Step], secrets: list[str]) -> tuple[str, str]:
        """Returns (sentence, who wrote it: small | large | template)."""
        feedback = None
        plan = ["writer", "writer", "large"] if self.retry else ["writer", "large"]
        for attempt, role in enumerate(plan):
            r = self._call(role, steps, "write" + (" (large)" if role == "large" else "") + (" retry" if attempt == 1 and role == "writer" else ""),
                           P.WRITE_SYSTEM, P.write_user(e, feedback), max_tokens=120, task="write",
                           meta={"event": e, "event_id": e["event_id"], "key": e["event_id"], "attempt": attempt})
            res = check_summary(r.text, e, secrets)
            steps[-1].ok = res.ok
            steps[-1].note = "; ".join(res.failures)
            if res.ok:
                return r.text.strip(), ("large" if role == "large" else "small")
            feedback = res.failures
        return P.template_sentence(e), "template"

    # ------------------------------------------------------------------ one change
    def process(self, w: World, idx: int) -> dict:
        e = w.events[idx]
        secrets = w.secrets.get(e["event_id"], [])
        cands = w.open_tickets(e["ts"])
        steps: list[Step] = [Step("find change + mask", "rules", "rules")]
        row = {"event_id": e["event_id"], "ts": e["ts"], "service": e["service"], "path": e["path"],
               "changes": e["changes"], "escalated": []}

        if self.mode == "large":
            r = self._call("large", steps, "whole job (large)", P.WHOLE_SYSTEM, P.whole_user(e, cands),
                           json_mode=True, schema=P.WHOLE_SCHEMA, max_tokens=400, task="whole",
                           meta={"event": e, "event_id": e["event_id"], "key": e["event_id"],
                                 "ticket_options": [t["id"] for t in cands]})
            out = parse_json(r.text) or {}
            kind = out.get("kind") if out.get("kind") in KIND_IDS else None
            ticket = out.get("ticket") if out.get("ticket") in [t["id"] for t in cands] + [NONE_TICKET] else NONE_TICKET
            summary = str(out.get("summary") or "")
            res = check_summary(summary, e, secrets)
            steps[-1].ok = bool(out) and res.ok
            steps[-1].note = "; ".join(res.failures)
            row.update(kind=kind, ticket=ticket, ticket_top3=[ticket], summary=summary, summary_by="large",
                       summary_ok=res.ok, kind_alone=False, ticket_alone=False)
        else:
            # classic models: kind and ticket, with conformal sets
            kp = self.kind_model.proba(e)
            kset = self.conf_kind.predict_set(kp)
            if self.mode == "chain":
                for t in cands:
                    if t["id"] not in self.readings:
                        self._read_ticket(t, steps)
            tp, cache = self.ranker.proba(e, cands, self.readings, kp)
            tset = self.conf_ticket.predict_set(tp)
            steps.append(Step("name kind + rank tickets", "naive-bayes + logistic", "classic"))
            kind = max(kp, key=kp.get)
            ranked = sorted(tp, key=tp.get, reverse=True)
            ticket = ranked[0]
            kind_alone, ticket_alone = len(kset) == 1, len(tset) == 1
            if self.mode == "chain" and not (kind_alone and ticket_alone):
                kopts = None if kind_alone else kset
                topts = None if ticket_alone else [x for x in tset if x != NONE_TICKET][: self.max_opts]
                by_id = {t["id"]: t for t in cands}
                tickets = [by_id[x] for x in topts] if topts is not None else None
                r = self._call("large", steps, "decide (large)", P.DECIDE_SYSTEM, P.decide_user(e, kopts, tickets),
                               json_mode=True, schema=P.DECIDE_SCHEMA, max_tokens=150, task="decide",
                               meta={"event_id": e["event_id"], "key": e["event_id"], "kind_options": kopts,
                                     "ticket_options": topts})
                out = parse_json(r.text) or {}
                if kopts and out.get("kind") in kopts:
                    kind = out["kind"]
                    row["escalated"].append("kind")
                if topts is not None and out.get("ticket") in topts + [NONE_TICKET]:
                    ticket = out["ticket"]
                    row["escalated"].append("ticket")
                steps[-1].ok = bool(out)
            # sentence
            if self.mode == "chain":
                summary, by = self._write(e, steps, secrets)
            else:
                summary, by = P.template_sentence(e), "template"
            if by == "large":
                row["escalated"].append("summary")
            row.update(kind=kind, ticket=ticket, ticket_top3=ranked[:3], summary=summary, summary_by=by,
                       summary_ok=check_summary(summary, e, secrets).ok, kind_alone=kind_alone, ticket_alone=ticket_alone,
                       kind_set=kset[:4], ticket_set=tset[:4])
            self._pending = {"kp": kp, "tp": tp, "cache": cache}
        # last rule before anything is written
        problems = leak_check(row["summary"], secrets)
        steps.append(Step("leak check before write", "rules", "rules", ok=not problems, note="; ".join(problems)))
        if problems:
            row["summary"] = P.template_sentence(e)
            row["blocked_write"] = True
        row["kind_name"] = kind_name(row["kind"]) if row.get("kind") else ""
        row["steps"] = [s.__dict__ for s in steps]
        return row

    # ------------------------------------------------------------------ saving what it learned
    STATE_KEYS = ("kind_model", "ranker", "conf_kind", "conf_ticket", "gate", "readings")

    def state(self) -> dict:
        return {k: getattr(self, k) for k in self.STATE_KEYS}

    def load_state(self, st: dict) -> None:
        for k in self.STATE_KEYS:
            if k in st:
                setattr(self, k, st[k])

    # ------------------------------------------------------------------ a person labels it
    def take_pending(self) -> dict | None:
        """What the models saw for the last change, kept until a person labels it."""
        p, self._pending = self._pending, None
        return p

    def learn(self, w: World, idx: int, truth: dict, row: dict) -> None:
        if self.mode == "large" or self._pending is None:
            return
        self.learn_from(w.events[idx], self._pending, truth, row, idx)
        self._pending = None

    def learn_from(self, e: dict, p: dict, truth: dict, row: dict, idx: int = 0) -> None:
        """Update every classic model from one labelled change. Takes milliseconds."""
        self.conf_kind.update(p["kp"], truth["kind"])
        self.conf_ticket.update(p["tp"], truth["ticket"])
        self.kind_model.update(e, truth["kind"])
        self.ranker.update(p["cache"], truth["ticket"])
        # Trust only counts rows the chain was sure about, because those are the rows stage 3 would skip review on.
        if row.get("kind_alone") and row.get("ticket_alone") and not row.get("escalated"):
            approved_as_is = row["kind"] == truth["kind"] and row["ticket"] == truth["ticket"]
            self.gate.update(truth["kind"], approved_as_is, idx)
