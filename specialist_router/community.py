"""Stage 8: what people say, as real quotes. Public search APIs, a name filter, a reranker and diversity picking."""
import html
import json
import re
import urllib.parse
import urllib.request

from rapidfuzz import fuzz, utils

from specialist_router.resolve import canonical

TAGS = ["praise", "complaint", "suggestion or wish", "question", "comparison with another tool", "unrelated"]


def clean(text, limit=600):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()[:limit]


def get_json(url, headers=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "specialist-router", **(headers or {})}), timeout=30) as r:
        return json.loads(r.read())


def short(name):
    return re.sub(r"\s*\(.*?\)", "", name).strip()


def hacker_news(name, n=12):
    q = urllib.parse.urlencode({"query": f'"{short(name)}"', "tags": "comment", "hitsPerPage": n})
    return [{"url": f"https://news.ycombinator.com/item?id={h['objectID']}", "text": clean(h.get("comment_text"))}
            for h in get_json("https://hn.algolia.com/api/v1/search?" + q).get("hits", [])]


def github_issues(entry, token, n=8):
    c = canonical((entry.get("links") or {}).get("repo")) or ""
    if not token or not c.startswith("github.com/") or c.count("/") != 2:
        return []
    items = get_json(f"https://api.github.com/repos/{c.split('/', 1)[1]}/issues?state=all&sort=comments&per_page={n}",
                     {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    return [{"url": i["html_url"], "text": clean(f"{i['title']}. {i.get('body') or ''}"), "own_tracker": True}
            for i in items if isinstance(i, dict) and i.get("comments", 0) >= 2]


GENERIC = {"model", "models", "tools", "library", "framework", "based", "other", "general"}


def context(entry):
    """What else a comment can mention to show it means this project: its repository, and words of its subject."""
    paths = {c.split("/", 1)[1].lower() for url in (entry.get("links") or {}).values() if (c := canonical(url)) and "/" in c}
    about = " ".join([str(entry.get("category") or ""), *re.findall(r"\((.*?)\)", entry.get("name") or "")])
    words = {w for w in re.findall(r"[a-z]{5,}", about.lower()) if w not in GENERIC}
    return {"paths": {p for p in paths if "/" in p}, "words": words}


def plain(name):
    """One ordinary-looking word: no digit, no separator, no capital inside a lower-case word."""
    return bool(re.fullmatch(r"[A-Z]?[a-z]+|[A-Z]+", short(name)))


def about(text, context):
    low = text.lower()
    return any(p in low for p in context["paths"]) or sum(w in low for w in context["words"]) >= min(2, len(context["words"]) or 1)


def named(name, items, context=None):
    """Comments that name the project, plus everything from its own tracker. An ordinary word for a name also needs the
    subject or the repository mentioned."""
    words = re.findall(r"[^\W_]+", short(name).lower())
    if sum(map(len, words)) <= 3:  # "AMT" is also a tax and a chip feature
        return [i for i in items if i["text"] and i.get("own_tracker")]
    pattern = re.compile(r"(?<![^\W_])" + r"[\W_]*".join(map(re.escape, words)) + r"(?![^\W_])", re.I)
    unsure = context is not None and plain(name)
    return [i for i in items if i["text"] and (i.get("own_tracker") or pattern.search(i["text"]) and (not unsure or about(i["text"], context)))]


def pick(items, k=3):
    """Best first, skipping anything close to a quote already taken."""
    chosen = []
    for item in sorted(items, key=lambda i: -i["score"]):
        if all(fuzz.token_set_ratio(item["text"], c["text"], processor=utils.default_process) < 80 for c in chosen):
            chosen.append(item)
        if len(chosen) == k:
            break
    return chosen
