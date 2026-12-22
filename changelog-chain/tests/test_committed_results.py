"""The published numbers of the real run, worked out again from the committed rows. No model, key or scikit-learn needed."""
import json
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from smchain.mask import leak_check

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "results" / "real-cpu"
WAYS = ("classic", "chain", "large")


def pct(xs):
    xs = list(xs)
    return f"{100 * sum(xs) / len(xs):.1f}%"


def right(r):
    return r["ticket"] == r["truth"]["ticket"]


@pytest.fixture(scope="module")
def table():
    """{row label: [classic, chain, large]} as the README writes them."""
    cfg = yaml.safe_load((ROOT / "config" / "local-cpu.yaml").read_text())
    power = cfg.get("local_compute", {"watts": 35, "usd_per_kwh": 0.15})
    out = {}
    for way in WAYS:
        rows = [json.loads(line) for line in (REAL / f"rows-{way}.jsonl").read_text().splitlines()]
        assert len(rows) == 300
        steps = [s for r in rows for s in r["steps"]]
        large = [s for s in steps if s["tier"] == "large"]
        usd = sum(s["in_tokens"] * cfg["prices"][s["model"]]["input"] + s["out_tokens"] * cfg["prices"][s["model"]]["output"]
                  for s in large) / 1e6
        usd += sum(s["seconds"] for s in steps if s["tier"] == "small") * power["watts"] / 3.6e6 * power["usd_per_kwh"]
        for label, value in {
            "Ticket picked right": pct(map(right, rows)),
            "Kind named right": pct(r["kind"] == r["truth"]["kind"] for r in rows),
            "Ticket right, hard tickets": pct(right(r) for r in rows if r["truth"]["difficulty"] == "hard"),
            "Ticket right, changes with no ticket": pct(right(r) for r in rows if r["truth"]["difficulty"] == "no_ticket"),
            "Ticket right, first 100 (cold start)": pct(map(right, rows[:100])),
            "Secrets or emails leaked into the log": str(sum(bool(leak_check(r["summary"])) for r in rows)),
            "Large-model calls": str(len(large)),
            "Cost per 1,000 changes": f"${usd / len(rows) * 1000:.2f}",
            "Typical seconds per change": f"{statistics.median(sum(s['seconds'] for s in r['steps']) for r in rows):.1f}",
        }.items():
            out.setdefault(label, []).append(value)
    return out


def published(path, label):
    """The first three numbers of the first table row whose label starts like this."""
    line = next(ln for ln in path.read_text().splitlines() if re.match(rf"\| (?:Estimated )?{re.escape(label)}", ln, re.I))
    return [re.match(r"[$\d.,%]+", cell.strip()).group(0) for cell in line.split("|")[2:5]]


def test_the_readme_table_follows_from_the_committed_rows(table):
    for label, values in table.items():
        assert published(ROOT / "README.md", label) == values, label


def test_the_wiki_page_table_follows_from_the_committed_rows(table):
    page = ROOT.parent / "docs" / "changelog-chain.md"
    for label, name in (("Ticket picked right", "Right ticket"), ("Large-model calls", "Large-model calls"),
                        ("Cost per 1,000 changes", "Cost per 1,000 changes"),
                        ("Ticket right, changes with no ticket", "Right on changes with no ticket"),
                        ("Typical seconds per change", "Typical seconds per change")):
        assert published(page, name) == table[label], name


def test_the_saving_is_what_the_costs_give(table):
    _classic, chain, large = (float(v.strip("$")) for v in table["Cost per 1,000 changes"])
    saving = f"{100 * (1 - chain / large):.0f}%"
    assert saving == "63%"
    assert f"estimated {saving} less cost" in (ROOT / "README.md").read_text()


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash"), reason="needs bash")
@pytest.mark.parametrize("how, changed, code", [("replay", False, 0), ("replay", True, 1), ("live", True, 0)])
def test_a_replay_that_does_not_match_fails(tmp_path, how, changed, code):
    """The script, with a stand-in for smchain that writes the metrics it is told to."""
    for name in ("scripts/rerun_real.sh", "scripts/compare_metrics.py", "config/local-cpu.yaml", "results/real-cpu/metrics.json"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / name, tmp_path / name)
    metrics = json.loads((REAL / "metrics.json").read_text())
    if changed:
        metrics["chain"]["ticket_acc"] = 0.5
    (tmp_path / "wanted.json").write_text(json.dumps(metrics))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "smchain").write_text(f"#!/bin/sh\ncp wanted.json results/rerun-{how}/metrics.json\n")
    (bin_dir / "python").write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
    for tool in bin_dir.iterdir():
        tool.chmod(0o755)
    done = subprocess.run(["bash", "scripts/rerun_real.sh", how], cwd=tmp_path, capture_output=True, text=True,
                          env={"PATH": f"{bin_dir}:/usr/bin:/bin"})
    assert done.returncode == code, done.stdout + done.stderr
    assert ("chain.ticket_acc: 0.9133 -> 0.5" in done.stdout) == changed
    assert "full report:" in done.stdout
