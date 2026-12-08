"""End to end: all three ways run on the same changes, nothing leaks, and the CLI loop works."""
import csv
import json

from smchain.bench import run_bench
from smchain.cli import main


def test_bench_end_to_end(small_data, cfg, tmp_path):
    r = run_bench(cfg, small_data, tmp_path / "res", progress=False, sweep=False)
    for mode in ("classic", "chain", "large"):
        m = r[mode]
        assert m["leaks_in_written_rows"] == 0
        assert 0 <= m["ticket_acc"] <= 1 and m["n"] > 100
    assert r["classic"]["cost"]["calls"]["large"] == 0
    assert r["large"]["escalation_rate"] == 1.0
    assert r["chain"]["cost"]["calls"]["large"] < r["large"]["cost"]["calls"]["large"]
    assert (tmp_path / "res" / "report.md").read_text().startswith("# Results")
    # every written row in every mode passes the leak check
    for mode in ("classic", "chain", "large"):
        for line in (tmp_path / "res" / f"rows-{mode}.jsonl").open():
            row = json.loads(line)
            assert "tok_" not in row["summary"] and "@example" not in row["summary"]


def test_page_builds(small_data, cfg, tmp_path):
    run_bench(cfg, small_data, tmp_path / "res", progress=False, sweep=False)
    main(["page", "--results", str(tmp_path / "res"), "--out", str(tmp_path / "index.html")])
    html = (tmp_path / "index.html").read_text()
    assert "/*METRICS*/null" not in html and '"chain"' in html


def test_run_label_learn_loop(small_data, tmp_path, monkeypatch):
    from smchain.gitsource import build_repo

    repo = tmp_path / "repo"
    build_repo(small_data, repo)
    common = ["--repo", str(repo), "--tickets", str(small_data / "tickets.jsonl"), "--state", str(tmp_path / "st.pkl"),
              "--out", str(tmp_path / "log")]
    main(["run", *common, "--limit", "40"])
    main(["autolabel", "--data", str(small_data), "--out", str(tmp_path / "log")])
    main(["learn", *common])
    main(["run", *common, "--limit", "40", "--no-llm"])
    rows = list(csv.DictReader(next((tmp_path / "log").glob("changes-*.csv")).open()))
    assert len(rows) == 80
    assert len({r["event_id"] for r in rows}) == 80
