# Change-log chain

*Part of [specialist-router](../README.md). It shares no code with the catalog chain. The first command block starts at the
repository root; everything after it runs from this folder.*

**Small models first. A large model only when a check fails.**

This demo does one job with a chain of cheap steps, and measures it against handing the whole job to one large model: what it gets right, what it costs, how slow it is, and where it loses.

The job: every change to a repository of service config becomes one plain sentence in a change log, tied to the ticket that asked for it.

```
evt-00412  orders-api  deploy.yaml  "orders-api now runs 6 replicas instead of 4."  Scaling  CHG-1187  sure
```

Everything here is synthetic: ten invented services, invented tickets and people, `example.com` addresses and documentation-only IP ranges. The design is inspired by a general pattern (a model that learns from the corrections people already make), not by any company's system.

## The result in short

On 300 synthetic changes the chain picked the right ticket for **91.3%**, and Claude Opus doing the whole job for **89.7%**. That gap is about five changes, so read it as a tie. The chain cost an **estimated 63% less**: $2.97 against $8.02 per 1,000 changes. These numbers follow from the files in [`results/real-cpu/`](results/real-cpu/), and `scripts/rerun_real.sh replay` works them out again.

The two sides did not get the same help, and the chain does not win everywhere:

- **The chain was given the right answer after every change** and learned from it. **Opus got no history and no examples.**
- The chain was slower: 11.9 seconds for a typical change on a 4-core CPU, against an assumed 4.2 for one API call.
- The chain was weaker on changes that have no ticket: 83.3% against 96.7%.
- The cost is estimated from text length at the configured prices, not billed, and no cheaper large model was tried.

Everything behind this is under [Results](#results).

## Try it in two minutes

You need Python 3.10 or newer. No GPU, no API key.

```bash
cd changelog-chain
python -m venv .venv && . .venv/bin/activate
python -m pip install -e .
smchain demo
```

> **The demo is a simulation.** It uses simulated language models with assumed error rates, so its numbers (chain 88.1% and large 88.1% on tickets, $2.08 against $7.94 per 1,000 changes) are **not** the real-run headline (91.3% against 89.7%, $2.97 against $8.02, see [Results](#results)). To replay the real run instead: `scripts/rerun_real.sh replay` (no models or key, about two minutes; see [`docs/REAL-RUN.md`](docs/REAL-RUN.md)).

`smchain demo` generates the config repo and tickets, runs the job three ways on the same 581 changes, prints the comparison, and builds a results page at `results/latest/demo.html`. Open that file in a browser. It writes only to `data/` and `results/latest/`, which git ignores. It walks through the chain step by step and lets you teach the classic model yourself.

## The three kinds of model

| | What it is | What it does here | Runs on |
|---|---|---|---|
| **Classic** | Naive Bayes and a logistic ranker from scikit-learn. Not a language model. | Names the kind of change and picks the ticket. Learns from every row a person corrects, in milliseconds. | Any laptop |
| **Small LLM** | Two 3B-parameter models behind any OpenAI-compatible server (Ollama, llama.cpp, vLLM). | One reads each ticket once into fields. The other writes the sentence. | Modest machines, one per model if you like |
| **Large LLM** | A large Claude model; `config/chain.yaml` configures `claude-opus-5-5` at low effort. | Only called when a step fails a check or the classic model is not sure. Gets a narrowed question, not the whole job. | The API |

Plain rules sit between every step: find the change, mask secrets and emails before any model sees them, check every model answer, and run a final leak check before anything is written.

The masking rules only catch what they describe: a secret-sounding name anywhere in a key (`db.credentials.primary`), a few known token shapes, a password inside a URL, long random-looking strings and email addresses. A short password in free text, or a secret shaped like an ordinary word, gets through, and the final leak check uses the same rules. Email pseudonyms are a keyed hash. Before you use real data, set `SMCHAIN_MASK_SALT` to a private value and keep it the same between runs; with the public default, anyone with this code can test a guessed address against a pseudonym. `smchain run` warns when it is not set. The benchmark and demo ignore it, so that committed results replay.

**Model licences.** Qwen2.5 3B, the reader used here, is under the Qwen Research License, which restricts commercial use. Llama 3.2 3B has its own community licence. Check both before using this at work, or point the config at models whose licences allow your use (they will need their own run: the numbers below are for these two).

## How the chain decides it is sure

The classic models give probabilities, but probabilities alone are not a promise. The chain uses **conformal prediction**: it keeps a running record of how surprised the model was on past labelled changes, and for a new change it keeps every answer that would not be more surprising than 90% of those. That targets a 90% chance the right answer is among those kept; with a model that keeps changing it is not a formal guarantee. If only one answer survives, the model acts alone. If several do, the large model gets just those options.

That gives one knob, `alpha` in `config/chain.yaml`. Lower alpha means the classic model acts alone less often, the large model is called more, and the result is more accurate and more expensive. The benchmark sweeps it.

## It learns from the people who use it

A person fills in the right ticket in the change log, and the classic models update on the spot:

```bash
smchain run          # process new commits, append rows to changelog/changes-<date>.csv
# ...fill in your_ticket (and your_kind if the kind was wrong)...
smchain learn        # the classic models learn from every labelled row
```

`smchain autolabel` fills the labels from the answer key, so you can watch the loop without typing.

Trust is meant to be earned per kind of change: a kind would only stop needing review after **30 "sure" answers in a row that a person approved without an edit**. Three stages, of which only the first is built:

1. **Watch** (built). The chain fills every row, marks it "sure" or not, and a person checks each one.
2. **Suggest** (design, not built). The person only confirms or fixes, with "sure" rows listed first. Today rows are in commit order.
3. **Trusted** (design, not built). A kind that passed the bar is written without review, with spot checks. Today the code counts the streaks and nothing acts on them.

## Results

### Real run: small models on a CPU, Claude Opus as the large model

> **Read this first.** The two small models are real: Qwen2.5 3B and Llama 3.2 3B, 4-bit, served by llama.cpp on a 4-core CPU with no GPU, and timed. The classic models, checks and masking are real. The **large model is Claude Opus** (the exact version was not recorded), which answered every large-model prompt without the answer key. There was no API key on the machine, so its answers went through a queue instead of API calls; they are committed in [`results/real-cpu/stand-in/`](results/real-cpu/stand-in/) and the run replays from them. **Accuracy is measured. Cost and large-model speed are worked out, not billed or timed** (see below).
>
> Limits of how Opus answered: it is called a stand-in in the run's files because it answered through a queue, not the API. The exact version and the harness were not recorded. The 300 baseline prompts were answered 30 to a batch in one shared context, and the chain's 177 in five batches, not as independent API calls, so an API run could score differently. The answer key was on the same disk, and keeping it out of reach was by instruction only.

How cost and speed were worked out:

- **Tokens:** each large-model prompt and answer is counted as characters / 4, plus 150 reasoning tokens per answer, because a large model thinks before it answers and that is billed.
- **Cost:** those tokens priced at the rates configured for the large model in `config/chain.yaml`, $4 per million input tokens and $20 per million output tokens. These are the Claude Opus prices in the config; the exact Opus version that answered was not recorded. Small models ran locally, so they have no API bill; the only cost counted for them is electricity (35 W, $0.15 per kWh), about 2 cents per 1,000 changes. The chain's whole cost is its 177 large-model calls.
- **Large-model seconds:** an assumed API speed of 1.2 s per call plus 3,000 prompt tokens and 70 output tokens a second.
- **Fairness:** the chain's own large-model calls are counted exactly the same way, so the cost and speed gap comes only from how many large-model calls each side makes, how long they are, and the small models' real CPU time.

300 changes, 612 tickets, processed in order. The classic models and the chain answer a change, then learn the right answer before the next one. That assumes every row is labelled, correctly and at once, which real use will not manage. **The large-model baseline does not learn and gets no history**: no labelled examples, only the open tickets and the service list. A large model given recent labelled changes might do better; that was not tried.

| | Classic only (no LLM) | Small-model chain | Claude Opus alone (through a queue) |
|---|---|---|---|
| Ticket picked right | 70.0% | 91.3% | 89.7% |
| Kind named right | 95.0% | 100.0% | 100.0% |
| Ticket right, hard tickets | 63.2% | 85.3% | 80.9% |
| Ticket right, changes with no ticket | 30.0% | 83.3% | 96.7% |
| Ticket right, first 100 (cold start) | 50.0% | 86.0% | 88.0% |
| Secrets or emails leaked into the log | 0 | 0 | 0 |
| Right when it said sure | 100.0% (of 78) | 95.2% (of 126) | n/a |
| Changes that called the large model | 0% | 58.3% (33.3% in the second half) | 100% |
| Large-model calls | 0 | 177 | 300 |
| Cost per 1,000 changes (worked out as above) | $0.00 | $2.97 | $8.02 |
| ... of which small models (local, electricity only) | $0.00 | $0.02 | $0.00 |
| ... of which large-model calls | $0.00 | $2.95 | $8.02 |
| Typical seconds per change, ticket reading counted | 0.0 | 11.9 | 4.2 (assumed API speed) |
| Slowest 5%, ticket reading counted | 0.0 | 33.4 | 4.4 (assumed API speed) |
| Typical seconds per change, ticket reading not counted | 0.0 | 7.2 | 4.2 (assumed API speed) |
| Slowest 5%, ticket reading not counted | 0.0 | 14.8 | 4.4 (assumed API speed) |

Full report: [`results/real-cpu/report.md`](results/real-cpu/report.md). How it was run, what each file proves, and how to rerun it: [`docs/REAL-RUN.md`](docs/REAL-RUN.md). A second live run from empty caches gave byte-identical answers from both small models and the same accuracy on every measure. The results page, [`docs/index.html`](docs/index.html), shows this run.

What it says:

- **The chain tied with Claude Opus on the main job, with help Opus did not get.** 91.3% against 89.7% on tickets, a gap of about five changes in 300. The chain was given the right answer after every change; Opus got no history.
- **It got there at an estimated 63% less cost**, and the gap widens as it learns: in the last 100 changes the chain's estimate is about $0.16 per 100 changes against $0.80 for the large model. This holds against a model priced at those rates, without prompt caching. It is not a claim against cheaper models: at a quarter of those rates the baseline's token counts would cost about $2.00 per 1,000 changes, less than the chain's $2.97. No cheaper model was run, so its accuracy is unknown.
- **It was slower, and weaker on changes with no ticket.** 11.9 seconds for a typical change on a CPU against an assumed 4.2, and 83.3% against 96.7% when no ticket exists. More in [docs/LIMITS.md](docs/LIMITS.md).
- **Naming the kind is easy for a classic model.** 95% with no language model at all.
- **Picking the ticket is where language models help, and the large one does much of it.** On the same 300 changes (`python scripts/ablation.py`, no models needed):

  | Ticket picked right | |
  |---|---|
  | Classic ranker alone | 70.0% |
  | Classic ranker + the small reader's ticket fields, no large model | 79.0% |
  | Full chain (adds large-model decisions when the classic models are unsure) | 91.3% |
- **The small writer passes the mechanical checks, which is less than being right.** It wrote 290 of the 300 sentences and every one passed: names the service and the new values, no numbers that are not in the change, up/down words agree with a single numeric change, nothing the leak rules catch. The checks do not look at old values, at added against removed, or at the rest of the wording, and some sentences state things that did not happen.

### Note: a later rerun, files not in this repository

**The per-call files of this rerun were not committed, so its numbers cannot be checked here.** The result above is the one the committed files prove. The rerun is kept as a note because it measured the tokens that the table above estimates (December 2026). Same 300 changes and the same code; the small models' answers came from a separate live CPU run; every large-model prompt (185 for the chain, 300 for Opus alone) was sent on its own to `claude-opus-5-5` at low effort through headless Claude Code on a subscription, and the usage each call reported was recorded. It did not go through the API or this repo's SDK client, so nothing was billed. The chain was given the right answer after every change and Opus got no history, as above. Thinking tokens are counted in output; about 570 tokens per call that Claude Code adds itself were subtracted from input.

| | Small-model chain | Claude Opus alone |
|---|---|---|
| Ticket picked right | 90.3% | 90.3% |
| Kind named right | 100.0% | 100.0% |
| Changes that called the large model | 59.3% | 100% |
| Large-model input tokens, measured (estimated by characters / 4) | 122,004 (82,986) | 497,154 (324,716) |
| Large-model output tokens, measured (estimated) | 8,283 (29,808) | 26,291 (56,946) |
| Cost per 1,000 changes at $4 / $20, measured tokens | $2.18 | $8.38 |

Characters / 4 undercounts these prompts by about a third, and the 150-token reasoning allowance overcounts the output. The two errors pull in opposite directions: the estimate was close for Opus alone and too high for the chain. On the rerun's measured tokens the chain cost 74% less.

### Simulated run

This section is a **simulation, not the real run above**. `smchain demo` runs the same benchmark in about a minute with simulated language models (assumed error rates in `config/sim.yaml`), so anyone can see the method without models or a key. Its numbers differ from the real-run headline. On 581 changes it shows the same shape: chain 88.1% and large 88.1% on tickets, $2.08 against $7.94 per 1,000 changes. Committed report: [`results/sim/report.md`](results/sim/report.md), page: [`docs/sim.html`](docs/sim.html) (`make sim` rewrites both).

Where the chain loses to the large model, and the limits of these runs: [docs/LIMITS.md](docs/LIMITS.md).

## Run it against real models

1. Install [Ollama](https://ollama.com) on one or more machines and pull the two small models:
   ```bash
   ollama pull qwen2.5:3b
   ollama pull llama3.2:3b
   ```
2. Install the Claude SDK and sign in:
   ```bash
   python -m pip install -e '.[anthropic]'
   ant auth login   # or set ANTHROPIC_API_KEY
   ```
3. Point `config/chain.yaml` at your machines (each model has its own `base_url`), then start small:
   ```bash
   smchain bench --mode real --limit 100 --out results/real
   smchain page --results results/real
   ```
   100 changes through all three ways is a few hundred large-model calls. Check the prices in `config/chain.yaml` against current pricing before you run more.

**No GPU, no Ollama, no key?** That is how the committed real run was made, and [`docs/REAL-RUN.md`](docs/REAL-RUN.md) records every setting, file and checksum. To rerun it with the same models, settings and changes:

```bash
python -m pip install 'llama-cpp-python[server]==0.3.38'
scripts/pull_gguf_dockerhub.sh models      # the exact model files, checked by sha256
scripts/serve_small_models.sh models       # reader on :8081, writer on :8082, context 4096
scripts/rerun_real.sh live                 # 300 changes, then compares with results/real-cpu
```

`scripts/rerun_real.sh replay` does the same from the committed answers in about two minutes, with no models at all, and fails if any number differs. For an exact match, install the versions the run used first: `python -m pip install -e . -c constraints-real-run.txt`.

In that config the large model is `backend: queue`. Unanswered prompts go to `results/real-cpu/stand-in/pending.jsonl`; answer them (by hand, with another model, or with the API) as JSON lines in `answers-*.jsonl`, and rerun until nothing is pending. Small-model answers are cached, so reruns are fast. To use the API instead, change the large model to `backend: anthropic`.

[`docs/DEPLOY.md`](docs/DEPLOY.md) shows how to spread the steps across machines, with a Docker Compose file for the simple case. [`docs/DESIGN.md`](docs/DESIGN.md) explains every step and check.

## What is in this folder

```
config/chain.yaml      the chain: models, machines, alpha, trust bar, prices
config/sim.yaml        the assumed error rates for simulated runs
src/smchain/
  generate.py          synthetic services, changes and tickets
  gitsource.py         builds a real git repo of YAML and reads changes back from it
  mask.py              secrets and emails out before any model sees text
  learner.py           the classic models, conformal prediction, the trust gate
  llm.py               OpenAI-compatible client, Claude client, simulator
  chain.py             the chain itself
  checks.py            every check a model answer has to pass
  bench.py, report.py  the three-way benchmark and its report
  cli.py               the smchain command
results/real-cpu/      the committed real run: results, every model call (trace), answers, server logs, checksums
scripts/               pull the exact models, serve them, rerun the real run and compare; the ablation
results/sim/           the committed simulated run
docs/index.html        the results page for the real run (docs/sim.html for the demo)
constraints-real-run.txt  the package versions of the real run, for an exact replay
tests/                 offline tests; one works the real-run table out again from the committed rows
```

## License

MIT
