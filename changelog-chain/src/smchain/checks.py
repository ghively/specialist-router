"""Deterministic checks. These decide when the chain calls the large model.

A check is a plain rule a reviewer can read and trust. If a small model's output fails one, the
chain retries once, then hands that one step to the large model. Nothing here is a model.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .catalog import KIND_IDS, SERVICES
from .mask import SECRET_TOKEN, leak_check

NUM_RE = re.compile(r"(?<![A-Za-z])\d+(?:[.:/-]\d+)*")
MAX_WORDS = 45


@dataclass
class CheckResult:
    ok: bool
    failures: list[str] = field(default_factory=list)


def event_text(event: dict) -> str:
    """Everything a summary is allowed to draw facts from."""
    parts = [event["path"], event["service"], event["file"]]
    for ch in event["changes"]:
        parts += [ch["key"], ch["old"], ch["new"], *ch.get("added", []), *ch.get("removed", [])]
    return " ".join(parts)


def required_facts(event: dict) -> list[str]:
    """What a correct one-line summary has to mention, beyond the service name."""
    facts = []
    for ch in event["changes"][:3]:
        leaf = ch["key"].split(".")[-1]
        if ch.get("masked"):
            facts.append(leaf)
        elif ch.get("added") or ch.get("removed"):
            facts.extend((ch.get("added") or []) + (ch.get("removed") or []))
        elif leaf == "image" and ":" in ch["new"]:
            facts.append(ch["new"].rsplit(":", 1)[1])
        else:
            facts.append(ch["new"])
    return facts


def _mentions(text: str, fact: str) -> bool:
    t = text.lower()
    f = fact.lower()
    return f in t or f.replace("_", " ") in t or f.replace("_percent", "%") in t


def check_summary(summary: str, event: dict, known_secrets: list[str] | tuple = ()) -> CheckResult:
    """Is this sentence safe and faithful to the change it describes?"""
    fails = []
    s = (summary or "").strip()
    if not s:
        return CheckResult(False, ["empty"])
    if len(s.split()) > MAX_WORDS:
        fails.append(f"longer than {MAX_WORDS} words")
    if "\n" in s.strip():
        fails.append("more than one line")
    if event["service"].lower() not in s.lower():
        fails.append("does not name the service")
    for fact in required_facts(event):
        if not _mentions(s, fact):
            fails.append(f"leaves out '{fact}'")
    fails += _direction(s, event)
    allowed = event_text(event)
    for num in NUM_RE.findall(s):
        if num not in allowed:
            fails.append(f"invents the number '{num}'")
    if SECRET_TOKEN not in s:
        fails += leak_check(s, known_secrets)
    else:
        fails += leak_check(s.replace(SECRET_TOKEN, ""), known_secrets)
    return CheckResult(not fails, fails)


UP_WORDS = re.compile(r"\b(increas\w*|rais\w*|rais|bump\w* up|grew|higher|up from|scal\w* up|more)\b", re.I)
DOWN_WORDS = re.compile(r"\b(decreas\w*|lower\w*|reduc\w*|cut|down from|scal\w* down|fewer|less)\b", re.I)


def _num(v: str) -> float | None:
    m = re.fullmatch(r"(\d+(?:\.\d+)?)(m|Mi|Gi)?", v.strip())
    return float(m.group(1)) * (1024 if m.group(2) == "Gi" else 1) if m else None


def _direction(summary: str, event: dict) -> list[str]:
    """A sentence that says 'raised' for a value that went down is wrong, even if every number is right."""
    if len(event["changes"]) != 1:
        return []
    ch = event["changes"][0]
    a, b = _num(ch["old"]), _num(ch["new"])
    if a is None or b is None or a == b:
        return []
    if b > a and DOWN_WORDS.search(summary) and not UP_WORDS.search(summary):
        return ["says it went down, it went up"]
    if b < a and UP_WORDS.search(summary) and not DOWN_WORDS.search(summary):
        return ["says it went up, it went down"]
    return []


def parse_json(text: str) -> dict | None:
    """Pull one JSON object out of a model's reply, tolerating code fences and chatter around it."""
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def check_ticket_fields(fields: dict | None, ticket_text: str) -> tuple[CheckResult, dict]:
    """Validate what the ticket reader pulled out. Invented values are dropped, not trusted.

    Returns (result, cleaned_fields). The result fails only for broken output (not JSON, a
    service or kind that is not on the list); a value that is not in the ticket is removed and
    noted, because the rest of the reading is still useful.
    """
    if fields is None:
        return CheckResult(False, ["not valid JSON"]), {}
    fails, notes = [], []
    clean = {"service": fields.get("service"), "kind": fields.get("kind"),
             "key": fields.get("key"), "value": fields.get("value")}
    for k in clean:
        if clean[k] in ("", "null", "none", "None", "unknown"):
            clean[k] = None
        if clean[k] is not None and not isinstance(clean[k], str):
            clean[k] = str(clean[k])
    if clean["service"] is not None and clean["service"] not in SERVICES:
        fails.append(f"service '{clean['service']}' is not in the catalog")
    if clean["kind"] is not None and clean["kind"] not in KIND_IDS:
        fails.append(f"kind '{clean['kind']}' is not on the list")
    if clean["value"] is not None and clean["value"].lower() not in ticket_text.lower():
        notes.append("value not found in the ticket text, dropped")
        clean["value"] = None
    clean["notes"] = notes
    return CheckResult(not fails, fails), clean
