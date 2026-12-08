"""Build the static demo page (docs/index.html) from a metrics.json. The page has no outside dependencies."""

from __future__ import annotations

import json
from pathlib import Path

TEMPLATE = Path(__file__).with_name("page_template.html")


def build_page(metrics_path: Path, out: Path) -> Path:
    metrics = json.loads(Path(metrics_path).read_text())
    for mode in ("classic", "chain", "large"):  # the page only needs the summary numbers
        if mode in metrics:
            metrics[mode].pop("kind_acc_by_kind", None)
    data = json.dumps(metrics, separators=(",", ":")).replace("</", "<\\/")
    html = TEMPLATE.read_text().replace("/*METRICS*/null", data)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    return out
