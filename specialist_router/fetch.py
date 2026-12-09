"""Stage 2: project pages, cached on disk. Hosts that publish Markdown need no extraction."""
import contextlib
import hashlib
import re
import socket
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from specialist_router.resolve import canonical

AGENT = {"User-Agent": "specialist-router"}
_resolve = socket.getaddrinfo
_lock = threading.Lock()
_users = 0


def _ipv4_first(host, port, family=0, *args, **kwargs):
    """A network whose IPv6 route is dead leaves every connection waiting on its first address: try the IPv4 ones first."""
    found = _resolve(host, port, family, *args, **kwargs)
    return sorted(found, key=lambda a: a[0] != socket.AF_INET)


@contextlib.contextmanager
def ipv4_first():
    """Prefer IPv4 addresses for the duration of the block only; safe when several threads fetch at once."""
    global _users
    with _lock:
        _users += 1
        socket.getaddrinfo = _ipv4_first
    try:
        yield
    finally:
        with _lock:
            _users -= 1
            if not _users:
                socket.getaddrinfo = _resolve


LIMIT = 600_000
# answers that mean there is no public page; Hugging Face says 401 for a repository that is not there
GONE = (401, 404, 410, 451)


def page_urls(entry):
    links = entry.get("links") or {}
    out = []
    for url in (links.get("hf"), links.get("repo"), links.get("home")):
        c = canonical(url) or ""
        parts = (url or "").split("?")[0].split("#")[0].rstrip("/").split("/")
        if c.startswith("huggingface.co/") and c.count("/") == 2:
            out.append(f"https://huggingface.co/{parts[3]}/{parts[4]}/raw/main/README.md")
        elif c.startswith("github.com/") and c.count("/") == 2:
            base = f"https://raw.githubusercontent.com/{parts[3]}/{parts[4].removesuffix('.git')}/HEAD/"
            out += [base + n for n in ("README.md", "readme.md", "README.rst")]
    return list(dict.fromkeys(out))


def download(url):
    with ipv4_first(), urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=15) as r:
        return r.read(LIMIT).decode("utf-8", "replace")


def page(entry, cache, get=download):
    """The page text, "" if the project has none, None if no host could say (try again later; nothing is cached)."""
    f = Path(cache) / (hashlib.sha1(entry["key"].encode()).hexdigest()[:20] + ".md")
    if f.exists():
        return f.read_text()
    text, unsure = "", False
    for url in page_urls(entry):
        for wait in (5, 20, None):
            try:
                text = get(url)
                break
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    unsure = unsure or e.code not in GONE
                    break
                if wait is None:
                    return None
                time.sleep(wait)
            except Exception:
                unsure = True
                break
        if text:
            break
    if not text and unsure:
        return None
    text = re.sub(r"\x00", "", text)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text)
    return text


def pages(entries, cache, workers=12):
    with ThreadPoolExecutor(workers) as pool:
        return dict(zip((e["key"] for e in entries), pool.map(lambda e: page(e, cache), entries)))
