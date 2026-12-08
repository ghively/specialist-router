"""What each part adds to picking the ticket, on the committed real run's 300 changes. No models, no key.

The middle row is the classic ranker given the small reader's ticket fields, with no large model at all. The
fields come from the committed reader cache; a ticket the small model could not read validly gets none.

Usage, from the repository root: python scripts/ablation.py
"""

import json
import tempfile
from pathlib import Path

from smchain.bench import load_config, prepare_data
from smchain.chain import Runner, World
from smchain.checks import check_ticket_fields, parse_json
from smchain.llm import CachedLLM
from smchain.mask import DEMO_SALT, Masker
from smchain import prompts as P

LIMIT = 300


class CacheOnly:
    """Stands where the model server would be: a prompt missing from the cache stops the script."""

    model, tier = "qwen2.5:3b", "small"

    def complete(self, *args, **kwargs):
        raise SystemExit("a ticket prompt is not in the committed cache; the data or prompts have changed")


def read_ticket(reader: CachedLLM, t: dict) -> dict:
    r = reader.complete(P.READ_SYSTEM, P.read_user(t), json_mode=True, schema=P.READ_SCHEMA, max_tokens=150)
    res, clean = check_ticket_fields(parse_json(r.text), f"{t['title']} {t['body']}")
    return clean if res.ok else {}


def ticket_accuracy(cfg: dict, world: World, truth: dict, reader: CachedLLM | None) -> float:
    runner, right = Runner("classic", cfg), 0
    for i in range(LIMIT):
        if reader:
            for t in world.open_tickets(world.events[i]["ts"]):
                if t["id"] not in runner.readings:
                    runner.readings[t["id"]] = read_ticket(reader, t)
        row = runner.process(world, i)
        want = truth[row["event_id"]]
        right += row["ticket"] == want["ticket"]
        runner.learn(world, i, want, row)
    return right / LIMIT


def main() -> None:
    cfg = load_config("config/local-cpu.yaml")
    with tempfile.TemporaryDirectory() as d:
        events, tickets, truth, _ = prepare_data(Path(d), cfg["data"]["events"], cfg["data"]["seed"])
    world = World.build(events, tickets, Masker(DEMO_SALT))
    reader = CachedLLM(CacheOnly(), Path(cfg["models"]["reader"]["cache"]))
    committed = json.loads(Path("results/real-cpu/metrics.json").read_text())
    for label, acc in (("classic ranker", ticket_accuracy(cfg, world, truth, None)),
                       ("classic ranker + small reader's fields", ticket_accuracy(cfg, world, truth, reader)),
                       ("full chain (committed result)", committed["chain"]["ticket_acc"])):
        print(f"{acc * 100:5.1f}%  {label}")


if __name__ == "__main__":
    main()
