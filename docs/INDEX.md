# Project wiki

What this project is and where everything lives. Start with a chain's page, then follow its links.

| Page | What it covers |
|---|---|
| [Catalog chain](catalog-chain.md) | Purpose, data flow, models, harness, results, limits |
| [Change-log chain](changelog-chain.md) | The same, for the demo |
| [Side by side](compare.md) | Differences, shared ideas, what each could borrow |
| [Many-model team](many-model-team.md) | Where the project began and what happened |
| [Glossary](glossary.md) | The words used here |

## The project in four sentences

[mlwiki](https://github.com/ghively/mlwiki) is a catalog of small models and classic methods. This repository holds the chain of
small models that fills part of it: it copies sentences from each project's own page. It began as a larger team of many small
models, and how it got from there to here is in [many-model-team.md](many-model-team.md). A second, unrelated demo of model
chaining, on made-up change-log data, lives in [`changelog-chain/`](../changelog-chain/README.md).

## The two chains

| | Catalog chain | Change-log chain |
|---|---|---|
| Where | repository root | `changelog-chain/` |
| Job | Quote project pages into catalog entries | Turn config changes into change-log lines |
| Data | Real project pages | Synthetic |
| When unsure | Holds the sentence back | Asks a large model |
| Run by | `specialist_router/engine.py` and `pipelines/*.toml` | `smchain` (`changelog-chain/src/smchain/`) |
| Connected to mlwiki | Yes | No |

## Read this for that

| You want to | Read |
|---|---|
| Understand the current chain | [catalog-chain.md](catalog-chain.md); to run it, [../README.md](../README.md) |
| Understand the many-model idea, its data flow and what happened to it | [many-model-team.md](many-model-team.md) |
| See what was measured on the current chain | [findings.md](findings.md) |
| See measurements of the earlier design that wrote prose | [history.md](history.md) |
| See the first plan, before anything was measured | [design.md](design.md) |
| Work on the change-log demo | [changelog-chain.md](changelog-chain.md), then [its README](../changelog-chain/README.md) and `docs/DESIGN.md` |

`design.md` and `history.md` are records of the past. They do not describe how things work now. Much of the code and
documentation was written by AI agents.

## Code map

| Path | What belongs there |
|---|---|
| `specialist_router/engine.py` | The harness: runs a pipeline file's stages, sends model calls to servers, retries |
| `specialist_router/steps/` | The stages themselves (`encyclopedia.py` for catalog work, `claims.py` for checking and gating) |
| `specialist_router/write.py` | Prompts for picking, judging and writing |
| `specialist_router/members.py`, `serve.py` | The small non-chat models and the server that hosts them |
| `specialist_router/fetch.py`, `parse.py`, `facts.py` | Plain code: pages, structure, values |
| `pipelines/extractive.toml` | **The chain in use** |
| `pipelines/encyclopedia.toml`, `factcheck.toml` | The earlier many-model design |
| `ops/release.py` | Collects what passed into the released file |
| `ops/` (the rest) | Training and testing scripts from the experiments |
| `examples/`, `tests/` | Offline demo and tests; neither talks to a real model |
| `changelog-chain/` | Self-contained: its own package, config, tests, results and documents |

## Checks

    uv run python -m unittest discover -s tests                       # catalog chain
    uv run python examples/demo.py
    cd changelog-chain && python -m venv .venv && . .venv/bin/activate                 # change-log chain
    python -m pip install -e '.[dev]' && python -m pytest -q
