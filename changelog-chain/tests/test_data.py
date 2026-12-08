"""The synthetic data is deterministic and free of anything real."""
import ipaddress
import re

from smchain.generate import generate, read_jsonl
from smchain.gitsource import build_repo, read_events

EMAIL = re.compile(r"[\w.+-]+@([\w-]+\.)+[a-z]{2,}", re.I)
IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?\b")
ALLOWED_NETS = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24", "10.0.0.0/8")]


def test_same_seed_same_data(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    generate(a, 80, seed=11)
    generate(b, 80, seed=11)
    for f in ("commits.jsonl", "tickets.jsonl", "truth.jsonl"):
        assert (a / f).read_text() == (b / f).read_text()


def test_only_example_domains_and_reserved_ips(small_data):
    text = "".join((small_data / f).read_text() for f in ("commits.jsonl", "tickets.jsonl"))
    for m in EMAIL.finditer(text):
        assert m.group(0).lower().endswith(("example.com", "example.net", "example.org")), m.group(0)
    for m in IP.finditer(text):
        net = ipaddress.ip_network(m.group(0), strict=False)
        assert any(net.subnet_of(a) for a in ALLOWED_NETS), m.group(0)


def test_git_repo_round_trip(small_data, tmp_path):
    repo = tmp_path / "repo"
    build_repo(small_data, repo)
    events = read_events(repo)
    truth = {t["event_id"] for t in read_jsonl(small_data / "truth.jsonl")}
    assert events, "no events read back"
    assert {e["event_id"] for e in events} <= truth
    assert all(e["changes"] for e in events)
    # reading from the last commit gives nothing new
    assert read_events(repo, events[-1]["sha"]) == []
