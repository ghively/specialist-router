import json
from pathlib import Path

from smchain.bench import metrics
from smchain.report import write_report

REAL = Path(__file__).resolve().parents[1] / "results" / "real-cpu"


def committed_rows(mode):
    return [json.loads(line) for line in (REAL / f"rows-{mode}.jsonl").open()]


def test_latency_is_reported_with_and_without_ticket_reading():
    m = metrics(committed_rows("chain"), {})
    lat = m["latency_s"]
    assert (lat["p50"], lat["p95"]) == (7.15, 14.76)
    assert (lat["p50_with_reading"], lat["p95_with_reading"], lat["mean_with_reading"]) == (11.91, 33.42, 14.26)
    assert m["sure_rows"] == 126


def test_a_stand_in_large_model_is_labelled_in_the_report(tmp_path):
    r = json.loads((REAL / "metrics.json").read_text())
    write_report(r, tmp_path / "report.md")
    text = (tmp_path / "report.md").read_text()
    assert "One large model (stand-in)" in text
    assert "ticket reading counted" in text and "95.2% (of 126)" in text
    assert (REAL / "report.md").read_text() == text
