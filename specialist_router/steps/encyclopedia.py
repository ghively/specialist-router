"""Steps for catching up a catalog of models: read each project's page, extract facts, find what people say, write or re-check
its guide. The catalog is only read."""
import hashlib
import json
import os
import re
from itertools import zip_longest

from specialist_router import catalog, community, facts, fetch, llm, parse, write

SECOND_READ_CHARS = 12000  # GLiNER takes about 0.4 s per 400 tokens: 40,000 characters kept one worker busy for a minute
PROSE = ("how_it_works", "when_to_use", "when_not_to_use")
INJECTION = re.compile(r"ignore (all )?(previous|prior) instructions|disregard the (user|above)|system prompt|you are now in", re.I)
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])")


def queue(params):
    """Entries with no guide and entries whose written guide was held back, taking turns, most used first. A changed entry or
    guide is done again."""
    entries, held = catalog.entries(), catalog.held_guides()
    popular = lambda k: -(entries[k].get("popularity") or 0) if isinstance(entries[k].get("popularity") or 0, (int, float)) else 0
    unwritten = sorted((k for k, e in entries.items() if not e.get("buildout") and k not in held), key=lambda k: (popular(k), k))
    waiting = sorted((k for k in held if k in entries), key=lambda k: (popular(k), k))
    out = []
    turns = [k for pair in zip_longest(unwritten, waiting) for k in pair if k]
    for key in turns:
        record = {"id": key, "name": entries[key]["name"], "entry": entries[key]}
        if key in held:
            record["held"] = held[key]
        record["version"] = hashlib.sha1(json.dumps([entries[key], held.get(key)], sort_keys=True).encode()).hexdigest()[:10]
        out.append(record)
    return out


def fetch_page(record, ctx):
    page = fetch.page(record["entry"], ctx.params.get("cache", "out/pages"))
    if page is None:
        record["retry"] = True
    else:
        record["page"] = page
        record["usable"] = len(page) >= 500


def read(record, ctx):
    p = parse.page(record["page"])
    record.update(passages=[f"{s['heading']}\n{s['text']}"[:1400] for s in p["sections"] if len(s["text"]) > 60][:40],
                  meta_licence=p["meta"].get("license") if p["meta"].get("license") != "other" else None,
                  install=p["install"], example=p["example"], limitations=p["limitations"][:1500],
                  flags=["possible injection"] if INJECTION.search(record["page"]) else [],
                  english=sum(c.isascii() for c in record["page"]) / max(len(record["page"]), 1) > 0.85)


def extract(record, ctx):
    template = {"licence": "verbatim-string", "parameter_count": "verbatim-string", "release_date": "verbatim-string"}
    record["extracted"] = ctx.chat("nuextract", llm.extract, template, record["page"]) or {}


extract.roles = ("nuextract",)


def second_extract(record, ctx):
    if ctx.has("extractor"):
        record["spans"] = ctx.worker("extractor", {"text": record["page"][:SECOND_READ_CHARS]}, timeout=40) or {}


def agree(record, ctx):
    found, spans = {}, record.get("spans") or {}
    for field, key, label in (("licence", "licence", "software license"), ("params", "parameter_count", "parameter count"),
                              ("released", "release_date", "release date")):
        first = (record.get("extracted") or {}).get(key)
        found_spans = (spans.get("entities", spans) or {}).get(label) or []
        others = [o if isinstance(o, str) else o.get("text") for o in found_spans]
        value = next((v for o in others if (v := facts.agree(first, o, record["page"]))), None)
        if field == "licence" and record.get("meta_licence"):
            found[field] = {"value": str(record["meta_licence"]), "how": "page metadata"}
        elif value:
            found[field] = {"value": value, "how": "two extractors"}
    size = facts.estimate(record["entry"], (found.get("params") or {}).get("value") or record["entry"].get("params"))
    if size:
        found["footprint_gb"] = {"value": size, "how": "estimated from size"}
    record["facts"] = found
    record["advice"] = write.advice(record["entry"])


def select(record, ctx):
    record["selected"] = {}
    for field, (_, query) in write.FIELDS.items():
        if field == "when_not_to_use":
            # asked about limits with no limits stated, the writer makes them up from whatever it is shown
            if record.get("limitations"):
                record["selected"][field] = [record["limitations"]]
            continue
        scores = ctx.worker("rerank", {"query": f"{record['name']}: {query}", "texts": record["passages"]}) or []
        record["selected"][field] = [record["passages"][i] for i in sorted(range(len(scores)), key=lambda i: -scores[i])[:3]]


select.roles = ("rerank",)


def discussions(record, ctx):
    got = []
    for search in (lambda: community.hacker_news(record["name"]),
                   lambda: community.github_issues(record["entry"], os.environ.get("GITHUB_TOKEN"))):
        try:
            got += search()
        except Exception as e:  # a search engine saying no is not a failed record
            record.setdefault("errors", []).append(f"search: {type(e).__name__}")
    record["comments"] = community.named(record["name"], got, community.context(record["entry"]))


def quotes(record, ctx):
    record["quotes"] = []
    comments = record.get("comments") or []
    if not comments:
        return
    texts = [c["text"] for c in comments]
    scores = ctx.worker("rerank", {"query": f"experience using {record['name']}", "texts": texts})
    tags = ctx.worker("tag", {"texts": texts, "labels": community.TAGS})
    if scores and tags:
        rated = [{**c, "score": s, "tag": t[0]} for c, s, t in zip(comments, scores, tags) if t[0] != "unrelated"]
        chosen = community.pick(rated, 6)
        # no screen, no quotes: a stranger's words are published only after the abuse and personal-data check
        passed = ctx.worker("screen", {"texts": [q["text"] for q in chosen]}) if chosen and ctx.has("screen") else None
        record["quotes"] = [{k: q[k] for k in ("url", "text", "tag")} for q, ok in zip(chosen, passed or []) if ok][:3]


quotes.roles = ("rerank", "tag", "screen")


def compose(record, ctx):
    record["written"] = {}
    for field, passages in (record.get("selected") or {}).items():
        got = ctx.chat("writer", write.ask, record["name"], field, passages) if passages else None
        if got:
            record["written"][field] = {"text": got[0], "quotes": [passages[i - 1] for i in got[1]]}


compose.roles = ("writer",)


def compose_page(record, ctx):
    """Measured: the same model writes about three times more good sentences from the page than from three selected passages, at the
    same accuracy. So it is handed the page; claims are later checked against the passages that match each sentence."""
    record["written"] = {}
    page = (record.get("page") or "")[:write.PAGE_CHARS]
    for field in write.RULES:
        got = ctx.chat("writer", write.ask_chat, record["name"], field, [page]) if page else None
        if got:
            record["written"][field] = {"text": got[0], "quotes": []}


compose_page.roles = ("writer",)


def pick_claims(record, ctx):
    """Claims are sentences copied from the page, chosen by number, so each one is its own quote and cannot say more than the page."""
    record["written"], record["claims"] = {}, []
    cands = write.candidates((record.get("page") or "")[:write.PAGE_CHARS])
    picked = ctx.chat("writer", write.pick, record["name"], cands) if cands else {}
    if picked is None:  # the call failed: that is not "nothing worth picking"
        record["retry"] = True
        return
    for field, sentences in picked.items():
        record["written"][field] = {"text": " ".join(sentences), "quotes": []}
        record["claims"] += [{"name": record["name"], "field": field, "sentence": s, "quote": s, "scores": {}} for s in sentences]


pick_claims.roles = ("writer",)


def claims_from(record, fields):
    record["claims"] = [{"name": record["name"], "field": field, "sentence": s.strip(), "quote": quote, "scores": {}}
                        for field, text, quote in fields for s in SENTENCE.split(text) if len(s.strip()) > 10]


def written_claims(record, ctx):
    claims_from(record, [(f, w["text"], "\n".join(w["quotes"])) for f, w in (record.get("written") or {}).items()])


def held_claims(record, ctx):
    """Install, example and community fields are quoted material, checked another way."""
    claims_from(record, [(f, record["held"].get(f) or "", "") for f in PROSE])
