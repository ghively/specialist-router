"""Every prompt the chain and the baseline send, in one place, so a reviewer can read them all."""

from __future__ import annotations

import json

from .catalog import KIND_IDS, KINDS, SERVICES


def catalog_text() -> str:
    lines = [f"- {svc}: also called {', '.join(aliases)}" for svc, aliases in SERVICES.items()]
    return "Services:\n" + "\n".join(lines)


def kinds_text(kinds: list[str] | None = None) -> str:
    return "\n".join(f"- {k}: {KINDS[k][0]}" for k in (kinds or KIND_IDS))


def change_json(event: dict) -> str:
    keep = {"service": event["service"], "file": event["path"], "commit_message": event.get("message", ""),
            "changes": [{k: v for k, v in c.items() if k in ("key", "old", "new", "added", "removed")} for c in event["changes"]]}
    return json.dumps(keep, indent=1)


def ticket_line(t: dict) -> str:
    return f"{t['id']}: {t['title']}. {t['body']}"


# --- small model, step A: read one ticket into fields (done once per ticket) -----------------
READ_SYSTEM = (
    "You read one change ticket and fill in fixed fields. Answer with one JSON object and nothing else.\n"
    "Fields:\n"
    '  "service": the service the ticket is about, as one canonical name from the list, or null\n'
    '  "kind": what kind of change it asks for, one id from the list, or null if it asks for no config change\n'
    '  "key": the config setting it names (for example replicas, request_ms, allowed_cidrs), or null\n'
    '  "value": the new value exactly as written in the ticket, or null if the ticket gives none\n'
    "Never invent a value. Tokens like <person-1a2b3c> and [MASKED SECRET] are masked data; copy them as they are."
)

READ_SCHEMA = {
    "type": "object",
    "properties": {"service": {"type": ["string", "null"]}, "kind": {"type": ["string", "null"]},
                   "key": {"type": ["string", "null"]}, "value": {"type": ["string", "null"]}},
    "required": ["service", "kind", "key", "value"],
    "additionalProperties": False,
}


def read_user(ticket: dict) -> str:
    return f"{catalog_text()}\n\nKinds:\n{kinds_text()}\n\nTicket:\n{ticket_line(ticket)}"


# --- small model, step B: write the change in plain English ---------------------------------
WRITE_SYSTEM = (
    "You write one plain-English sentence, at most 30 words, saying what changed in a config file: "
    "which service, which setting, from what to what. Use the service name and values exactly as given. "
    "[MASKED SECRET] means a secret was changed: say it was rotated and never guess it. "
    "Tokens like <person-1a2b3c> stand for people: copy them exactly. Do not add numbers that are not in the change. "
    "Reply with the sentence only."
)


def write_user(event: dict, feedback: list[str] | None = None) -> str:
    u = f"Change:\n{change_json(event)}"
    if feedback:
        u += "\n\nYour last sentence was rejected because it " + "; ".join(feedback) + ". Write it again."
    return u


# --- large model, only when a check fails: decide what the small models could not --------------
DECIDE_SYSTEM = (
    "You help a change log. Small models were unsure about a config change. "
    "Pick the right answer from the options given. Answer with one JSON object and nothing else: "
    '{"kind": <one kind id from the options or null if not asked>, "ticket": <one ticket id from the options, or "none" if no ticket fits>}.'
)

DECIDE_SCHEMA = {
    "type": "object",
    "properties": {"kind": {"type": ["string", "null"]}, "ticket": {"type": ["string", "null"]}},
    "required": ["kind", "ticket"],
    "additionalProperties": False,
}


def decide_user(event: dict, kind_options: list[str] | None, tickets: list[dict] | None) -> str:
    parts = [f"{catalog_text()}", f"Change:\n{change_json(event)}"]
    if kind_options:
        parts.append("Kind options:\n" + kinds_text(kind_options))
    else:
        parts.append("Kind: not asked, answer null.")
    if tickets is not None:
        lines = [ticket_line(t) for t in tickets] + ['none: no ticket asked for this change']
        parts.append("Ticket options:\n" + "\n".join(lines))
    else:
        parts.append("Ticket: not asked, answer null.")
    return "\n\n".join(parts)


# --- the baseline: one large model does the whole job in one call ----------------------------
WHOLE_SYSTEM = (
    "You maintain a change log for a config repository. For one change you must: name its kind, find the ticket "
    "that asked for it among the open tickets (or say none), and write one plain-English sentence of at most 30 words "
    "saying which service, which setting, from what to what. Use values exactly as given; [MASKED SECRET] means a "
    "secret was rotated, never guess it; copy tokens like <person-1a2b3c> exactly; add no numbers that are not in "
    'the change. Answer with one JSON object and nothing else: {"kind": ..., "ticket": ..., "summary": ...}.'
)

WHOLE_SCHEMA = {
    "type": "object",
    "properties": {"kind": {"type": "string"}, "ticket": {"type": "string"}, "summary": {"type": "string"}},
    "required": ["kind", "ticket", "summary"],
    "additionalProperties": False,
}


def whole_user(event: dict, tickets: list[dict]) -> str:
    lines = [ticket_line(t) for t in tickets] or ["(no open tickets)"]
    return (f"{catalog_text()}\n\nKinds:\n{kinds_text()}\n\nOpen tickets:\n" + "\n".join(lines)
            + f"\n\nChange:\n{change_json(event)}")


def template_sentence(event: dict) -> str:
    """The rules-only sentence. Always faithful, never pretty. Used as the last fallback."""
    bits = []
    for ch in event["changes"][:3]:
        leaf = ch["key"].split(".")[-1]
        if ch.get("masked"):
            bits.append(f"{leaf} rotated")
        elif ch.get("added") or ch.get("removed"):
            if ch.get("added"):
                bits.append(f"{leaf} added {', '.join(ch['added'])}")
            if ch.get("removed"):
                bits.append(f"{leaf} removed {', '.join(ch['removed'])}")
        else:
            bits.append(f"{leaf} {ch['old']} -> {ch['new']}")
    return f"{event['service']} {event['file']}: " + "; ".join(bits)
