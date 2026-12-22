"""Masking, done by rules before any model sees anything, and checked again before anything is written.

Two kinds of sensitive value can show up in config history and tickets:

* secrets (tokens, passwords, keys): replaced by [MASKED SECRET]. Nobody downstream needs them.
* people's email addresses: replaced by a stable pseudonym like <person-3fa2c1>. The same address
  always gets the same pseudonym, so a ticket that says "grant <person-3fa2c1>" still lines up
  with the change that added <person-3fa2c1>, without any model learning who that is.

Rules, not a model, on purpose: the same input is always treated the same way, and a reviewer can read
what is caught. They only catch the shapes written here, and the final check before a row is written
uses the same rules, so it is not an independent safety net.
"""

from __future__ import annotations

import copy
import hashlib
import hmac
import math
import os
import re
import sys

SECRET_TOKEN = "[MASKED SECRET]"
SALT_ENV = "SMCHAIN_MASK_SALT"
DEMO_SALT = "demo-salt-change-me"  # public: only good enough for the synthetic data
SECRET_KEY_RE = re.compile(r"(pass(word|wd)?|secret|token|api[_-]?key|private[_-]?key|credential)", re.I)
SECRET_VALUE_RES = [
    re.compile(r"\btok_[A-Za-z0-9]{12,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]*"),  # JSON web token
    re.compile(r"\b[A-Za-z][A-Za-z0-9+.-]{0,30}://[^\s/:@]{0,100}:[^\s/]+@"),  # user:password@ in a URL
]
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PSEUDO_RE = re.compile(r"<person-[0-9a-f]{6}>")


def _entropy(s: str) -> float:
    if not s:
        return 0.0
    counts = {c: s.count(c) for c in set(s)}
    return -sum(n / len(s) * math.log2(n / len(s)) for n in counts.values())


def _classes(s: str) -> int:
    return sum(bool(re.search(p, s)) for p in (r"[a-z]", r"[A-Z]", r"[0-9]", r"[^A-Za-z0-9]"))


def looks_secret(value: str) -> bool:
    v = value.strip()
    if any(r.search(v) for r in SECRET_VALUE_RES):
        return True
    if " " in v:
        return False
    v = EMAIL_RE.sub("", v)  # addresses get a pseudonym, not a secret mask
    # long base64-style keys, which may hold slashes that cut them into short pieces
    if re.fullmatch(r"[A-Za-z0-9+/]{32,}={0,2}", v) and _entropy(v) > 4.2 and all(re.search(p, v) for p in ("[a-z]", "[A-Z]", "[0-9]")):
        return True
    # long, high-entropy strings with mixed character classes; URLs, paths and dotted names are checked piece by piece
    pieces = re.split(r"[/.?&=#:]", v) if "." in v or "/" in v else [v]
    return any(len(p) >= 16 and _entropy(p) > 3.5 and _classes(p) >= 3 for p in pieces)


def resolve_salt(cfg: dict) -> str:
    """The salt for email pseudonyms in day-to-day use: environment, then config, then the public demo salt."""
    salt = os.environ.get(SALT_ENV) or cfg.get("mask_salt")
    if salt and salt != DEMO_SALT:
        return salt
    print(f"warning: masking with the public demo salt, so anyone with this code can guess who a pseudonym is. "
          f"Set {SALT_ENV} to a private value.", file=sys.stderr)
    return DEMO_SALT


class Masker:
    def __init__(self, salt: str = DEMO_SALT):
        self.salt = salt.encode()

    def pseudonym(self, email: str) -> str:
        return "<person-" + hmac.new(self.salt, email.lower().encode(), hashlib.sha256).hexdigest()[:6] + ">"

    def text(self, text: str) -> tuple[str, int]:
        """Mask free text (a ticket, a commit message). Returns (masked, how many things were masked)."""
        n = 0
        for r in SECRET_VALUE_RES:
            text, k = r.subn(SECRET_TOKEN, text)
            n += k
        words = []
        for w in text.split(" "):
            core = w.strip(".,;:()[]'\"")
            if core and looks_secret(core) and not EMAIL_RE.fullmatch(core):
                words.append(w.replace(core, SECRET_TOKEN))
                n += 1
            else:
                words.append(w)
        text = " ".join(words)
        text, k = EMAIL_RE.subn(lambda m: self.pseudonym(m.group(0)), text)
        return text, n + k

    def value(self, key: str, value: str) -> tuple[str, bool]:
        # any part of the key: db.credentials.primary names a secret as much as db.password does
        if value and (SECRET_KEY_RE.search(key) or looks_secret(value)):
            return SECRET_TOKEN, True
        masked, _ = self.text(value)
        return masked, False

    def event(self, event: dict) -> tuple[dict, dict]:
        """Mask a change event. Returns (masked copy, report). The original is left untouched."""
        e = copy.deepcopy(event)
        report = {"secrets": 0, "emails": 0, "raw_secrets": []}
        for ch in e["changes"]:
            for field in ("old", "new"):
                masked, secret = self.value(ch["key"], ch[field])
                if secret:
                    report["secrets"] += 1
                    report["raw_secrets"].append(ch[field])
                report["emails"] += len(EMAIL_RE.findall(ch[field]))
                ch[field] = masked
            for field in ("added", "removed"):
                if field in ch:
                    items = [(x, *self.value(ch["key"], x)) for x in ch[field]]
                    raw = [x for x, _masked, secret in items if secret]
                    report["secrets"] += len(raw)
                    report["raw_secrets"] += raw
                    ch[field] = [masked for _x, masked, _secret in items]
            ch["masked"] = ch["new"] == SECRET_TOKEN or ch["old"] == SECRET_TOKEN
        e["message"], _ = self.text(e.get("message", ""))
        e["author"] = self.pseudonym(e["author"] + "@authors") if e.get("author") else ""
        return e, report

    def ticket(self, ticket: dict) -> dict:
        t = dict(ticket)
        t["title"], _ = self.text(t["title"])
        t["body"], _ = self.text(t["body"])
        return t


def leak_check(text: str, known_secrets: list[str] | tuple = ()) -> list[str]:
    """Last check before anything is written. Returns what is wrong; empty means safe to write."""
    problems = []
    for s in known_secrets:
        if s and s != SECRET_TOKEN and s in text:
            problems.append("contains a raw secret seen in the input")
    if any(r.search(text) for r in SECRET_VALUE_RES) or any(looks_secret(w.strip(".,;:()[]'\"`")) for w in text.split()):
        problems.append("contains something shaped like a secret")
    if EMAIL_RE.search(text):
        problems.append("contains a raw email address")
    return problems
