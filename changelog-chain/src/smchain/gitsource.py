"""Step 1 of the chain, and it is a rule, not a model: find every change in a git config repo.

`build_repo` turns the generated commits into a real git repository (via git fast-import, so it
is quick and the hashes are stable). `read_events` walks that repository, or any repository laid
out as services/<name>/<file>.yaml, and turns each commit into a structured change event: which
file, which keys, old value, new value. A rule cannot miss a change; a model could.
"""

from __future__ import annotations

from .catalog import parse_ts

import subprocess
from datetime import datetime
from pathlib import Path

import yaml

from .generate import read_jsonl

TRAILER = "Change-Event:"
COMMITTER = "config-bot <config-bot@example.com>"


def _yaml(obj: dict) -> str:
    return yaml.safe_dump(obj, sort_keys=False, default_flow_style=False)


def build_repo(data_dir: Path, repo_dir: Path) -> Path:
    """Create repo_dir as a git repository holding the generated config history."""
    commits = read_jsonl(Path(data_dir) / "commits.jsonl")
    repo_dir = Path(repo_dir)
    if (repo_dir / ".git").exists():
        return repo_dir
    repo_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo_dir)], check=True)
    # first state of every file comes from the first commit that touches it
    first: dict[str, dict] = {}
    for c in commits:
        first.setdefault(c["path"], c["before"])
    lines: list[bytes] = []

    def data(text: str) -> None:
        b = text.encode()
        lines.append(f"data {len(b)}\n".encode() + b + b"\n")

    t0 = int(parse_ts(commits[0]["ts"]).timestamp()) - 86400
    lines.append(b"commit refs/heads/main\n")
    lines.append(f"committer {COMMITTER} {t0} +0000\n".encode())
    data("Initial config import")
    for path in sorted(first):
        content = _yaml(first[path])
        lines.append(f"M 100644 inline {path}\n".encode())
        data(content)
    for c in commits:
        ts = int(parse_ts(c["ts"]).timestamp())
        lines.append(b"commit refs/heads/main\n")
        lines.append(f"author {c['author']} <{c['author']}@example.com> {ts} +0000\n".encode())
        lines.append(f"committer {COMMITTER} {ts} +0000\n".encode())
        data(f"{c['message']}\n\n{TRAILER} {c['event_id']}")
        lines.append(f"M 100644 inline {c['path']}\n".encode())
        data(_yaml(c["after"]))
    subprocess.run(["git", "-C", str(repo_dir), "fast-import", "--quiet"], input=b"".join(lines), check=True)
    subprocess.run(["git", "-C", str(repo_dir), "checkout", "-q", "main"], check=True)
    return repo_dir


def flatten(obj, prefix: str = "") -> dict[str, object]:
    out: dict[str, object] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(flatten(v, f"{prefix}{k}."))
    else:
        out[prefix[:-1]] = obj
    return out


def _s(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    return str(v)


def diff_files(before: dict, after: dict) -> list[dict]:
    """Key-level diff of two parsed YAML documents. Lists report what was added and removed."""
    a, b = flatten(before or {}), flatten(after or {})
    changes = []
    for key in sorted(set(a) | set(b)):
        if a.get(key) == b.get(key):
            continue
        ch = {"key": key, "old": _s(a.get(key)), "new": _s(b.get(key))}
        if isinstance(a.get(key), list) or isinstance(b.get(key), list):
            old_l, new_l = a.get(key) or [], b.get(key) or []
            ch["added"] = [str(x) for x in new_l if x not in old_l]
            ch["removed"] = [str(x) for x in old_l if x not in new_l]
        changes.append(ch)
    return changes


class _CatFile:
    """One long-lived `git cat-file --batch` process, so reading 1,000 blobs stays fast."""

    def __init__(self, repo: Path):
        self.p = subprocess.Popen(["git", "-C", str(repo), "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def get(self, spec: str) -> str | None:
        assert self.p.stdin and self.p.stdout
        self.p.stdin.write(spec.encode() + b"\n")
        self.p.stdin.flush()
        header = self.p.stdout.readline().decode().split()
        if len(header) < 3 or header[1] == "missing":
            return None
        size = int(header[2])
        body = self.p.stdout.read(size)
        self.p.stdout.read(1)
        return body.decode()

    def close(self) -> None:
        if self.p.stdin:
            self.p.stdin.close()
        self.p.wait()


def read_events(repo: Path, since_sha: str | None = None) -> list[dict]:
    """Every commit after since_sha that changes a services/<svc>/<file>.yaml file, oldest first."""
    rng = f"{since_sha}..HEAD" if since_sha else "HEAD"
    log = subprocess.run(["git", "-C", str(repo), "log", "--reverse", "--format=%x1e%H%x1f%P%x1f%aI%x1f%an%x1f%B%x1d", "--name-only", rng],
                         check=True, capture_output=True, text=True).stdout
    cat = _CatFile(Path(repo))
    events = []
    try:
        for rec in log.split("\x1e"):
            rec = rec.strip("\n")
            if not rec:
                continue
            sha, parents, ts, author, rest = rec.split("\x1f", 4)
            if not parents.strip():
                continue  # the first commit is the starting point, not a change
            body, _, names = rest.partition("\x1d")
            msg_lines = [ln for ln in body.strip().splitlines()]
            event_id = next((ln.split(":", 1)[1].strip() for ln in msg_lines if ln.startswith(TRAILER)), sha[:12])
            message = "\n".join(ln for ln in msg_lines if not ln.startswith(TRAILER)).strip()
            paths = [p for p in names.strip().splitlines() if p.startswith("services/") and p.endswith(".yaml")]
            for path in paths:
                before = cat.get(f"{sha}^:{path}")
                after = cat.get(f"{sha}:{path}")
                changes = diff_files(yaml.safe_load(before) if before else {}, yaml.safe_load(after) if after else {})
                if not changes:
                    continue
                parts = path.split("/")
                events.append({"event_id": event_id if len(paths) == 1 else f"{event_id}:{path}", "sha": sha, "ts": ts,
                               "author": author, "message": message, "path": path, "service": parts[1],
                               "file": parts[-1], "changes": changes})
    finally:
        cat.close()
    return events
