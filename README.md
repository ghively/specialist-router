# specialist-router

A team of small local models and plain code that fills in [mlwiki](https://github.com/ghively/mlwiki), a catalog of small models. It copies sentences from each project's
own page instead of writing them, and holds back what it is not sure of.

**Start with the [index](docs/INDEX.md)** for what lives where. The [many-model team](docs/many-model-team.md) page tells how this
began with a dozen small models and why one 9B does most of the work today. A separate chaining demo on made-up data is in
[`changelog-chain/`](changelog-chain/README.md).

## Two projects in one repo

| | What it does | Where |
|---|---|---|
| **Model routing chain** | Sends each piece of work to the cheapest model that gets it right: a classic model first, small local models next, and a large model only when the cheap path is unsure or a check fails. On 300 synthetic changes it tied with Claude Opus doing the whole job (91.3% against 89.7%) at an estimated 63% less cost. The chain was given the right answer after every change; Opus got no history. | [`changelog-chain/`](changelog-chain/README.md) |
| **Catalog chain** | Fills in the mlwiki catalog with small local models that pick sentences from each project's own page; code copies them word for word. | This page |

Both are pipelines defined in a config file: the steps are fixed, plain checks sit between them, and the expensive model is an escalation path, not the default.

## What the catalog chain does

For each catalog entry:

1. **Fetch** the README or model card. Code only.
2. **Facts**, code only: the licence from the page's metadata, a memory footprint estimated from the catalog's parameter count, and
   advice lines from the entry's recorded fields.
3. **Pick** sentences for "how it works", "when to use it" and "when not to use it". A 9B model chooses sentence numbers; code
   copies the text.
4. **Judge** whether each pick is a good line: the 9B's probability of "yes". A small classifier trained on those scores can take
   its place; its weights are not shipped.
5. **Gate** on that score and a few plain rules.
6. **Check the subject**: for the two "when" fields, the 9B also says whether the sentence is about this project and not a sibling
   model or a dataset.

A separate script, [`ops/release.py`](ops/release.py), then collects what passed and drops any sentence whose words are not in the
cached page (ignoring case, punctuation and markup). That is the same copy the sentence was picked from, so it catches faults in
the chain, not later changes to the live page.

The chain is one TOML file, [`pipelines/extractive.toml`](pipelines/extractive.toml), run by a small engine
([`specialist_router/engine.py`](specialist_router/engine.py)).

## What was measured

On small samples, with labels from a hosted model:

- Copying beats writing: 96% of 268 picked sentences (75 entries) were supported by their page, against 67% of 450 claims when
  the 9B wrote the prose itself.
- With the 9B's score as the gate, on 60 other entries: 98 of 114 released lines were useful at a cut of 0.9, and 50 of 54 at 0.95.

Details are in [docs/findings.md](docs/findings.md); scope and limits in [docs/LIMITS.md](docs/LIMITS.md).

## Try it offline

Needs [uv](https://docs.astral.sh/uv/), which fetches Python and the packages on first use. No GPU, weights or model server.

    uv run python examples/demo.py                    # the chain on one made-up project
    uv run python -m unittest discover -s tests       # no test talks to a real model

In the demo a stand-in answers with canned rules in place of the 9B. It shows the hand-offs, not the quality.

## Run it on your own catalog

**1. A catalog folder**, such as a checkout of mlwiki. `data/catalog.json` holds families, then categories, then entries; see
[the example](examples/catalog/data/catalog.json). An entry needs `name` and `links` (`hf` or `repo`, from which the page is
downloaded). The catalog is only read.

**2. A model server.** One OpenAI-compatible server that returns log-probabilities, serving Qwen3.5-9B (Q4_K_M GGUF, not
included). It realistically needs a GPU. With llama.cpp:

    llama-server -m Qwen3.5-9B-Q4_K_M.gguf --host 127.0.0.1 --port 8197 --jinja --no-webui --cache-ram 0 -ngl 99 -c 32768 --parallel 4

Copy [`lanes.example.json`](lanes.example.json) to `lanes.json` and change the addresses if needed. For a server that swaps models,
end the address with `#model-name`.

**3. Run, then collect.**

    export MLWIKI=/path/to/catalog
    uv run python -m specialist_router.engine pipelines/extractive.toml --lanes lanes.json --out out/run-extractive --limit 20
    uv run python ops/release.py --results out/run-extractive

Released sentences are in `out/run-extractive/released.jsonl`. An entry whose page or model call failed is tried again on the next
run.

**Optional small judge.** `ops/distill.py` trains it, but no script here makes its training and test files and they are not
published, so you cannot rebuild it from this repository alone. With your own weights, serve them and add
`"useful": "http://127.0.0.1:8432"` to `lanes.json`:

    USEFUL=/path/to/weights uv run --with torch --with "transformers>=4.48,<5" python -m specialist_router.serve --members useful --port 8432

## What else is here

- `pipelines/encyclopedia.toml` and `factcheck.toml`: the earlier design. They need many more model servers
  ([`lanes.earlier.example.json`](lanes.earlier.example.json)) and fitted weights that are not shipped; without them they release
  nothing.
- `ops/`: the release step, plus training and testing scripts from the experiments. Most of those need claim and label files that
  are not published.
- [docs/](docs/INDEX.md): findings, history and the original design.
- `changelog-chain/`: a self-contained demo with its own package and tests.

## Licence

[MIT](LICENSE). The models it calls have their own licences.
