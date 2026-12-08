"""Model types 2 and 3: the language models, behind one small interface.

Backends:

* openai_compat: any server that speaks the OpenAI chat API. Ollama, llama.cpp's server, vLLM and
  LM Studio all do, so each small step can live on a different modest machine.
* anthropic: Claude through the official SDK, used here as the large model.
* sim: a simulator with written-down error rates, so the whole pipeline runs with no GPU and no
  API key (CI, first look). Its quality numbers are assumptions, not measurements.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import os
import random
import re
import time
import urllib.request
from dataclasses import dataclass, field


@dataclass
class LLMResult:
    text: str
    in_tokens: int
    out_tokens: int
    seconds: float
    model: str
    tier: str
    error: str | None = None
    simulated: bool = False
    extra: dict = field(default_factory=dict)


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class OpenAICompatLLM:
    def __init__(self, model: str, base_url: str = "http://localhost:11434/v1", tier: str = "small",
                 api_key_env: str | None = None, timeout: float = 120.0, temperature: float = 0.0):
        self.model, self.base_url, self.tier = model, base_url.rstrip("/"), tier
        self.api_key = os.environ.get(api_key_env, "") if api_key_env else ""
        self.timeout, self.temperature = timeout, temperature

    def complete(self, system: str, user: str, *, json_mode: bool = False, schema: dict | None = None,
                 max_tokens: int = 300, task: str = "", meta: dict | None = None) -> LLMResult:
        body = {"model": self.model, "temperature": self.temperature, "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(f"{self.base_url}/chat/completions", data=json.dumps(body).encode(), headers=headers)
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read())
        except Exception as exc:  # network, timeout, bad status: the step fails and the chain moves on
            return LLMResult("", estimate_tokens(system + user), 0, time.perf_counter() - t0, self.model, self.tier, error=str(exc))
        dt = time.perf_counter() - t0
        text = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()  # some small models think out loud
        usage = data.get("usage") or {}
        return LLMResult(text, int(usage.get("prompt_tokens") or estimate_tokens(system + user)),
                         int(usage.get("completion_tokens") or estimate_tokens(text)), dt, self.model, self.tier)


class AnthropicLLM:
    """Claude via the official SDK. Credentials: `ant auth login`, or ANTHROPIC_API_KEY."""

    def __init__(self, model: str = "claude-opus-5-5", tier: str = "large", effort: str | None = "low", client=None):
        self.model, self.tier, self.effort = model, tier, effort
        if client is None:
            import anthropic  # optional dependency: pip install -e .[anthropic]

            client = anthropic.Anthropic()
        self.client = client

    def complete(self, system: str, user: str, *, json_mode: bool = False, schema: dict | None = None,
                 max_tokens: int = 2000, task: str = "", meta: dict | None = None) -> LLMResult:
        kwargs: dict = {"model": self.model, "max_tokens": max(max_tokens, 2000), "system": system,
                        "messages": [{"role": "user", "content": user}]}
        output_config: dict = {}
        if self.effort:
            output_config["effort"] = self.effort
        if schema:
            output_config["format"] = {"type": "json_schema", "schema": schema}
        if output_config:
            kwargs["output_config"] = output_config
        t0 = time.perf_counter()
        try:
            resp = self.client.messages.create(**kwargs)
        except Exception as exc:
            return LLMResult("", estimate_tokens(system + user), 0, time.perf_counter() - t0, self.model, self.tier, error=str(exc))
        dt = time.perf_counter() - t0
        if getattr(resp, "stop_reason", None) == "refusal":
            return LLMResult("", resp.usage.input_tokens, resp.usage.output_tokens, dt, self.model, self.tier, error="refusal")
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        return LLMResult(text, resp.usage.input_tokens, resp.usage.output_tokens, dt, self.model, self.tier)


class SimLLM:
    """A stand-in model with error rates you set in config/sim.yaml.

    It is told the right answers (from the generator's truth files) and gets them wrong at the
    configured rates, so the pipeline, the checks, the escalation logic and the cost accounting
    all run for real. What it cannot tell you is how good a real model is: that is what the real
    run is for.
    """

    def __init__(self, tier: str, profile: dict, truth: dict, ticket_truth: dict, seed: int = 0, name: str | None = None):
        self.tier, self.p, self.truth, self.ticket_truth, self.seed = tier, profile, truth, ticket_truth, seed
        self.model = name or f"sim-{tier}"

    def _rng(self, *parts) -> random.Random:
        h = hashlib.sha256("|".join(map(str, (self.seed, self.model, *parts))).encode()).hexdigest()
        return random.Random(int(h[:16], 16))

    def _timing(self, n_in: int, n_out: int) -> float:
        sp = self.p["speed"]
        return sp["overhead_s"] + n_in / sp["prompt_tps"] + n_out / sp["gen_tps"]

    def complete(self, system: str, user: str, *, json_mode: bool = False, schema: dict | None = None,
                 max_tokens: int = 300, task: str = "", meta: dict | None = None) -> LLMResult:
        meta = meta or {}
        rng = self._rng(task, meta.get("key", ""), meta.get("attempt", 0))
        text = {"read": self._read, "write": self._write, "decide": self._decide, "whole": self._whole}[task](rng, meta)
        n_in = estimate_tokens(system + user)
        n_out = estimate_tokens(text) + int(self.p.get("hidden_reasoning_tokens", 0))
        return LLMResult(text, n_in, n_out, self._timing(n_in, n_out), self.model, self.tier, simulated=True)

    # -- task simulators -------------------------------------------------------------------
    def _read(self, rng: random.Random, meta: dict) -> str:
        p = self.p["read"]
        t = self.ticket_truth[meta["ticket_id"]]
        if rng.random() < p["bad_json"]:
            return "Sure! The ticket is about the service."
        diff = t["difficulty"] if t["difficulty"] in p["service_acc"] else "medium"
        from .catalog import KIND_IDS, SERVICES

        svc = t["service"] if rng.random() < p["service_acc"][diff] else rng.choice([None, *list(SERVICES)])
        kind = t["kind"] if rng.random() < p["kind_acc"][diff] else rng.choice([None, *KIND_IDS])
        value = t["value"] if (t["value"] and rng.random() < p["value_acc"]) else None
        if value is None and rng.random() < p["invent_value"]:
            value = str(rng.randint(2, 99))
        return json.dumps({"service": svc, "kind": kind, "key": t["leaf"], "value": value})

    def _write(self, rng: random.Random, meta: dict) -> str:
        from .checks import required_facts

        p = self.p["write"]
        e = meta["event"]
        facts = required_facts(e)
        verb = rng.choice(["Changed", "Updated", "Set"])
        leaf = e["changes"][0]["key"].split(".")[-1].replace("_", " ")
        if e["changes"][0].get("masked"):
            s = f"Rotated the {e['changes'][0]['key'].split('.')[-1]} secret for {e['service']}."
        else:
            s = f"{verb} {leaf} on {e['service']} ({e['file']}) to {', '.join(facts)}."
        r = rng.random()
        if r < p["drop_fact"]:
            s = f"{verb} {leaf} on {e['service']} in {e['file']}."
        elif r < p["drop_fact"] + p["invent_number"]:
            s = s[:-1] + f", up from {rng.randint(100, 999)}."
        elif r < p["drop_fact"] + p["invent_number"] + p["too_long"]:
            s = s + " " + " ".join(["This was done as part of routine maintenance work."] * 5)
        return s

    def _decide(self, rng: random.Random, meta: dict) -> str:
        p = self.p["decide"]
        t = self.truth[meta["event_id"]]
        out: dict = {"kind": None, "ticket": None}
        if meta.get("kind_options"):
            opts = meta["kind_options"]
            out["kind"] = t["kind"] if (t["kind"] in opts and rng.random() < p["kind_acc"]) else rng.choice(opts)
        if meta.get("ticket_options") is not None:
            opts = list(meta["ticket_options"]) + ["none"]
            acc = p["ticket_acc"].get(t["difficulty"], 0.85)
            if t["ticket"] in opts and rng.random() < acc:
                out["ticket"] = t["ticket"]
            else:
                wrong = [o for o in opts if o != t["ticket"]]
                out["ticket"] = rng.choice(wrong) if wrong else "none"
        return json.dumps(out)

    def _whole(self, rng: random.Random, meta: dict) -> str:
        p = self.p["whole"]
        t = self.truth[meta["event_id"]]
        from .catalog import KIND_IDS

        kind = t["kind"] if rng.random() < p["kind_acc"] else rng.choice(KIND_IDS)
        opts = list(meta["ticket_options"]) + ["none"]
        acc = p["ticket_acc"].get(t["difficulty"], 0.85)
        if t["ticket"] in opts and rng.random() < acc:
            ticket = t["ticket"]
        else:
            wrong = [o for o in opts if o != t["ticket"]]
            ticket = rng.choice(wrong) if wrong else "none"
        summary = self._write(rng, meta)
        return json.dumps({"kind": kind, "ticket": ticket, "summary": summary})


def _key(model: str, system: str, user: str, schema: dict | None) -> str:
    h = hashlib.sha256()
    for part in (model, system, user, json.dumps(schema, sort_keys=True) if schema else ""):
        h.update(part.encode())
        h.update(b"\x00")
    return h.hexdigest()[:32]


class CachedLLM:
    """Wraps a real model and keeps every successful answer on disk, keyed by the exact prompt.

    A rerun with the same prompts reuses the answers (and the seconds they took), so a benchmark
    that has to be replayed does not pay for the small models twice.
    """

    def __init__(self, inner, path: Path):
        self.inner, self.path = inner, Path(path)
        self.model, self.tier = inner.model, inner.tier
        self.store: dict[str, dict] = {}
        if self.path.exists():
            for line in self.path.open():
                d = json.loads(line)
                self.store[d["key"]] = d

    def complete(self, system: str, user: str, *, json_mode: bool = False, schema: dict | None = None,
                 max_tokens: int = 300, task: str = "", meta: dict | None = None) -> LLMResult:
        k = _key(self.model, system, user, schema)
        if k in self.store:
            d = self.store[k]
            return LLMResult(d["text"], d["in"], d["out"], d["seconds"], self.model, self.tier, extra={"cached": True})
        r = self.inner.complete(system, user, json_mode=json_mode, schema=schema, max_tokens=max_tokens, task=task, meta=meta)
        if r.error is None:
            d = {"key": k, "text": r.text, "in": r.in_tokens, "out": r.out_tokens, "seconds": round(r.seconds, 3)}
            self.store[k] = d
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as fh:
                fh.write(json.dumps(d) + "\n")
        return r


class QueueLLM:
    """A large model answered out of band, for when there is no API key on the machine.

    Unanswered prompts are written to `pending` and fail for now. Someone (or another model) writes
    answers to `answers` as JSON lines {"key", "text"}, and the next run uses them. Tokens are
    estimated from the text and seconds from the sim speed profile, so both are marked as estimates.
    """

    def __init__(self, model: str, answers: Path, pending: Path, tier: str = "large", speed: dict | None = None,
                 hidden_tokens: int = 0):
        self.model, self.tier, self.hidden = model, tier, hidden_tokens
        self.answers_path, self.pending_path = Path(answers), Path(pending)
        self.speed = speed or {"overhead_s": 1.2, "prompt_tps": 3000, "gen_tps": 70}
        self.answers: dict[str, str] = {}
        for f in sorted(self.answers_path.parent.glob(self.answers_path.name)) if self.answers_path.parent.exists() else []:
            for line in f.open():
                if line.strip():
                    d = json.loads(line)
                    self.answers[d["key"]] = d["text"] if isinstance(d["text"], str) else json.dumps(d["text"])
        self.pending: set[str] = set()

    def complete(self, system: str, user: str, *, json_mode: bool = False, schema: dict | None = None,
                 max_tokens: int = 2000, task: str = "", meta: dict | None = None) -> LLMResult:
        k = _key(self.model, system, user, schema)
        tin = estimate_tokens(system + user)
        if k in self.answers:
            text = self.answers[k]
            tout = estimate_tokens(text) + self.hidden  # a real call also bills its (hidden) reasoning
            secs = self.speed["overhead_s"] + tin / self.speed["prompt_tps"] + tout / self.speed["gen_tps"]
            return LLMResult(text, tin, tout, secs, self.model, self.tier, extra={"estimated": True})
        if k not in self.pending:
            self.pending.add(k)
            self.pending_path.parent.mkdir(parents=True, exist_ok=True)
            with self.pending_path.open("a") as fh:
                fh.write(json.dumps({"key": k, "task": task, "system": system, "user": user, "schema": schema}) + "\n")
        return LLMResult("", tin, 0, 0.0, self.model, self.tier, error="pending")


class TraceLLM:
    """Writes every call (prompt, answer, tokens, seconds, where the answer came from) to a JSON lines file."""

    def __init__(self, inner, path: Path, mode: str, role: str):
        self.inner, self.path, self.mode, self.role = inner, Path(path), mode, role
        self.model, self.tier = inner.model, inner.tier

    def complete(self, system: str, user: str, *, json_mode: bool = False, schema: dict | None = None,
                 max_tokens: int = 300, task: str = "", meta: dict | None = None) -> LLMResult:
        r = self.inner.complete(system, user, json_mode=json_mode, schema=schema, max_tokens=max_tokens, task=task, meta=meta)
        extra = r.extra or {}
        source = ("simulated" if r.simulated else "cache of a live call" if extra.get("cached")
                  else "stand-in answer, tokens and seconds estimated" if extra.get("estimated") else "live call")
        m = meta or {}
        d = {"mode": self.mode, "role": self.role, "task": task, "event_id": m.get("event_id"), "ticket_id": m.get("ticket_id"),
             "attempt": m.get("attempt"), "model": r.model, "tier": r.tier, "source": source,
             "key": _key(self.model, system, user, schema), "system": system, "user": user, "schema": schema,
             "answer": r.text, "error": r.error, "in_tokens": r.in_tokens, "out_tokens": r.out_tokens,
             "seconds": round(r.seconds, 3)}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as fh:
            fh.write(json.dumps(d) + "\n")
        return r


def make_llm(spec: dict, *, mode: str, sim_profiles: dict | None = None, truth: dict | None = None,
             ticket_truth: dict | None = None, seed: int = 0):
    tier = spec.get("tier", "small")
    if mode == "sim":
        prof = (sim_profiles or {})[tier]
        return SimLLM(tier, prof, truth or {}, ticket_truth or {}, seed=seed, name=f"sim-{tier}")
    backend = spec["backend"]
    if backend == "sim":  # simulate just this one model inside a real run
        return SimLLM(tier, (sim_profiles or {})[tier], truth or {}, ticket_truth or {}, seed=seed, name=f"sim-{tier}")
    if backend == "queue":
        prof = (sim_profiles or {}).get(tier) or {}
        return QueueLLM(spec.get("model", "large-stand-in"), spec["answers"], spec["pending"], tier,
                        prof.get("speed"), int(prof.get("hidden_reasoning_tokens", 0)))
    if backend == "openai_compat":
        llm = OpenAICompatLLM(spec["model"], spec.get("base_url", "http://localhost:11434/v1"), tier,
                              spec.get("api_key_env"), float(spec.get("timeout", 120)))
        return CachedLLM(llm, spec["cache"]) if spec.get("cache") else llm
    if backend == "anthropic":
        return AnthropicLLM(spec.get("model", "claude-opus-5-5"), tier, spec.get("effort", "low"))
    raise ValueError(f"unknown backend {backend}")
