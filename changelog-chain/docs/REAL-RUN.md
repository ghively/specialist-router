# The real run: what was run, on what, and how to check it

This is the record behind [`results/real-cpu/`](../results/real-cpu/). It says exactly what ran, with which settings, what each committed file proves, and how to rerun it yourself and compare.

## In one paragraph

300 synthetic config changes (612 tickets) were processed three ways: classic models only, the small-model chain, and one large model doing the whole job. The two small models ran for real on a 4-core CPU with no GPU. The large model was Claude Opus (exact version not recorded), standing in for an API call: it answered every large-model prompt without API calls and was instructed not to look at the answer key. The chain picked the right ticket 91.3% of the time, the large model 89.7%, classic alone 70.0%. Cost per 1,000 changes, estimated: chain $2.97, large model $8.02. The chain was given the right answer after every change; the large model got no history. The chain was slower (11.9 s against an assumed 4.2 s for a typical change) and weaker on changes with no ticket (83.3% against 96.7%). Full numbers: [`results/real-cpu/report.md`](../results/real-cpu/report.md).

## What is measured and what is worked out

| | How it was obtained |
|---|---|
| Accuracy (ticket, kind, every breakdown) | **Measured.** Each answer is compared with the generator's answer key after the run. |
| Small-model answers, tokens, seconds | **Measured.** Real calls to llama.cpp, timed per call. Server logs are committed. |
| Large-model answers | **Real answers** from Claude Opus, committed word for word with their prompts. |
| Large-model tokens | **Estimated**: characters / 4 for prompt and answer, plus 150 reasoning tokens per answer. |
| Large-model cost | **Worked out**: those tokens at $4 per million input and $20 per million output, the prices configured for the large model in `config/chain.yaml`. These are the Claude Opus prices in the config; the exact Opus version that answered was not recorded. |
| Large-model seconds | **Assumed** API speed: 1.2 s per call plus 3,000 prompt tokens and 70 output tokens a second. |
| Small-model cost | Electricity only: 35 W at $0.15 per kWh, about 2 cents per 1,000 changes. No API bill, because they ran locally. |

The chain's own large-model calls are counted exactly like the large model's, so the cost gap comes only from how many large-model calls each side makes and how long they are.

## Machine and software

| | |
|---|---|
| CPU | Intel Xeon @ 2.30 GHz, 4 cores, 1 thread per core, no GPU |
| Memory | 15 GB |
| OS | Ubuntu 24.04.5 LTS (cloud container) |
| Benchmark | Python 3.13.18, numpy 2.5.3, scikit-learn 1.9.1, PyYAML 6.0.3 |
| Model servers | Python 3.12.3, llama-cpp-python 0.3.38 (`llama_cpp.server`, OpenAI-compatible) |

## The small models

| Role | Model | File | Source | sha256 |
|---|---|---|---|---|
| Reader (reads each ticket into fields) | Qwen2.5 3B Instruct, Q4_K_M | `qwen2.5-3b-q4km.gguf`, 1,929,903,008 bytes | Docker Hub `ai/qwen2.5:3B-Q4_K_M` | `48f4925de3417c3e259c5b460024ec9907458c52c9a7aab81269a4befd473e5e` |
| Writer (writes the sentence) | Llama 3.2 3B Instruct, Q4_K_M | `llama3.2-3b-q4km.gguf`, 2,019,377,440 bytes | Docker Hub `ai/llama3.2:3B-Q4_K_M` | `91651317fc958f8e6b4f1414cd71e2529ad335b4a6af9c3add2f5f09c822fba0` |

[`scripts/pull_gguf_dockerhub.sh`](../scripts/pull_gguf_dockerhub.sh) downloads these exact files by their sha256 (no Docker needed) and checks them. The models carry their own licenses: Qwen research license for Qwen2.5 3B, Llama 3.2 Community License for Llama 3.2. The Qwen research license restricts commercial use.

Server settings, as started by [`scripts/serve_small_models.sh`](../scripts/serve_small_models.sh):

- one server per model: reader on port 8081, writer on port 8082
- context 4,096 tokens (`--n_ctx 4096`), batch 512, everything else at llama-cpp-python 0.3.38 defaults, which means 2 threads each (half the cores)
- temperature 0 on every request, set by the benchmark (`src/smchain/llm.py`)
- calls one at a time; the two servers shared the 4 cores

## Chain settings and data

The run used [`config/local-cpu.yaml`](../config/local-cpu.yaml). Its `chain` and `data` sections are identical to the shipped [`config/chain.yaml`](../config/chain.yaml):

- alpha 0.1 for kind and ticket (conformal prediction: how sure the classic models must be to act alone)
- 30 changes of history before the classic models may act alone
- at most 6 ticket options passed to the large model when it is asked to decide
- one retry on the small model before a failed check goes to the large model
- trust bar: 30 "sure" answers in a row

Only the model wiring differs: llama.cpp instead of Ollama for the small models, with answer caches, and the large model read from committed answers instead of the API.

The data is synthetic: `smchain generate --events 600 --seed 7`, of which the first 300 changes were used (`--limit 300`). Generation is deterministic down to the git commit hashes of the generated config repo (head `931d5f6`). [`results/real-cpu/checksums.sha256`](../results/real-cpu/checksums.sha256) and [`data.sha256`](../results/real-cpu/data.sha256) list the sha256 of the four data files, so you can check you have the same changes and tickets.

## How the large model's answers were produced

The machine had no API key. The large model in the config is `backend: queue`: every prompt it would have sent to the API is written to a pending file, and answers are read back from `results/real-cpu/stand-in/answers-*.jsonl`, matched by a hash of the model name, system prompt, user prompt and schema.

The prompts were answered by Claude Opus, in parallel batches:

- **The single-model baseline:** 300 whole-job prompts in 10 batches of 30 (`answers-w00` to `answers-w09`).
- **The chain's escalations:** 177 prompts in 5 batches (`answers-c000` to `answers-c200`): 166 "decide" prompts picking a kind and ticket from narrowed options, 10 sentences and 1 ticket reading.

Prompts in a batch shared one context, so they were not independent calls as they would be through the API. The exact Opus version and the harness that ran the batches were not recorded.

Each batch was given these instructions, in full:

> You are standing in for a large language model inside a benchmark, because the machine has no API key. Your job: answer a batch of prompts exactly as that model would, one at a time, by reading and reasoning about each one yourself. [...] Open no file other than that input file and the output file. In particular do not open anything under the data directory, any truth or answer-key file, any results file, or the source code. The benchmark is measuring your unaided answers, so looking anything up would spoil it. Do not write a script, rules or keyword matching that answers the prompts for you. Decide each answer yourself. [...] Follow each system prompt to the letter: the exact JSON keys it asks for, values chosen only from the options the prompt lists [...]. Every prompt in the file must get exactly one answer.

Each batch reported back how many answers it wrote and which prompts it found ambiguous (for example a ticket asking to scale up when the change scaled down). The answers are committed unedited.

Be clear about one limit: the answer key was on the same disk, and the isolation was by instruction, not enforced by the system. The answers themselves are the check: they are committed with their prompts in the trace, so anyone can read them and see the model's judgment calls, including the ones the answer key marks wrong (the large model got 31 of 300 tickets wrong).

## Order of events (5 December 2026, UTC)

1. Model files downloaded and checked against their sha256; servers started.
2. Smoke test of the chain on 20 changes against the live servers (not part of the results; its calls appear in the server logs).
3. Large-model pass: 300 whole-job prompts queued, then answered.
4. Chain pass over 300 changes against the live servers, about an hour. Small-model answers were cached as they came in; the chain's large-model prompts were queued and answered in batches while it ran.
5. Replay of all three ways at 03:41 with every answer in place. Every small-model call came from the cache of step 4, and no large-model prompt was left unanswered.
6. The stand-in model's name in the config was changed to `large-claude` and the answer files re-keyed to match. Replayed again at 03:56: identical results.
7. Replayed once more with `--trace` at 04:12 to write the full call trace: identical results.
8. Live rerun from empty caches with servers started by `scripts/serve_small_models.sh`, through `scripts/rerun_real.sh live`, about 75 minutes (see "Checked here" below).

## The evidence, file by file

| File | What it shows |
|---|---|
| `results/real-cpu/report.md`, `metrics.json` | The results, and every number behind them. |
| `results/real-cpu/rows-{classic,chain,large}.jsonl` | Every change, one line each: what each way answered, the right answer, and for the chain every step it took (model, tokens, seconds, which check passed or failed). |
| `results/real-cpu/trace.jsonl.gz` | **Every model call** of the run: 637 small-model calls and 477 large-model calls, each with the full prompt, the answer, tokens, seconds and where the answer came from. Read it with `zcat`. |
| `results/real-cpu/cache/reader.jsonl`, `writer.jsonl` | The small models' answers as they came back from the servers, with tokens and seconds. |
| `results/real-cpu/stand-in/answers-*.jsonl` | The large model's 477 answers, word for word. |
| `results/real-cpu/server-logs/*.log.gz` | The llama.cpp server logs: model loading and settings, and per-request timings (`llama_perf_context_print`) for every request while the servers were up, including the 20-change smoke test. |
| `results/real-cpu/checksums.sha256` | sha256 of the run config and every committed result file. Passes on a fresh clone. |
| `results/real-cpu/models.sha256`, `data.sha256` | sha256 of the two model files and of the four synthetic data files. These files are not in the repo, so the sums can only be checked once you have downloaded the models or generated the data. |
| `results/real-cpu/live-rerun/` | The live rerun from empty caches: its metrics, report, and every number that differed (timing only). |

## Rerun it yourself

From a fresh clone:

```bash
python -m pip install -e .
sha256sum -c results/real-cpu/checksums.sha256   # the committed files: passes on a fresh clone
```

The model files and the data are not in the repo, so their sums are in separate files that need them first. Check the models after `scripts/pull_gguf_dockerhub.sh models` (run from this folder, so the paths match): `sha256sum -c results/real-cpu/models.sha256`. Check the data after `smchain generate --events 600 --seed 7`: `sha256sum -c results/real-cpu/data.sha256`.

**1. Replay (no models, about two minutes).** Recomputes every number from the committed answers, so you can see the results follow from them:

```bash
python -m pip install -e . -c constraints-real-run.txt   # the package versions listed above
scripts/rerun_real.sh replay
```

It prints `same results` if every number matches `results/real-cpu/metrics.json`. If any number differs it lists the differences and exits with an error.

**2. Live rerun of the small models (about an hour on 4 cores).** Same model files, same server settings, same 300 changes, empty caches:

```bash
python -m pip install 'llama-cpp-python[server]==0.3.38'
scripts/pull_gguf_dockerhub.sh models
scripts/serve_small_models.sh models
scripts/rerun_real.sh live
```

The large model's answers are still replayed from the committed files, so this checks the small models and the chain. If a small model answers differently on your machine, the chain may ask the large model something the committed answers do not cover; those prompts are listed in `results/rerun-live/pending.jsonl`. Answer them, or switch the large model to `backend: anthropic` with an API key.

**3. With the API for the large model.** In `config/local-cpu.yaml` set the large model to `{backend: anthropic, model: <a large model you have access to>, effort: low, tier: large}` and add that model's rates under `prices` in the same file and run `smchain bench --config config/local-cpu.yaml --limit 300 --no-sweep --out results/real-api`. This measures the large model's cost and speed instead of working them out.

## Checked here

- Regenerating the data with the same seed gives byte-identical files and the same git commit hashes.
- Replaying from the committed answers gives identical metrics (checked three times, including after the re-key).
- **Live rerun from empty caches, same machine, same model files and settings:** all 634 distinct small-model answers came back **byte-identical** to the committed ones, the chain asked the large model exactly the same questions (nothing pending), and every accuracy number matched. Only timing moved: the chain took 8.1 s per typical change instead of 7.2 (17.1 s instead of 14.8 for the slowest 5%), because other work shared the 4 cores during part of the rerun, which also nudged the electricity cost from $2.969 to $2.973 per 1,000 changes. The rerun's results and the full list of differences are in [`results/real-cpu/live-rerun/`](../results/real-cpu/live-rerun/).

## What this run does not prove

- **The large model's bill and speed.** They are worked out from text length and published rates, not read from an invoice or a timer.
- **That results generalise.** One synthetic job, 300 changes, one machine. A 1.6-point accuracy gap is about five changes, so chain and large model are tied on accuracy; the cost gap is the robust result.
- **Sentence quality or truth.** Every chain sentence passed the mechanical checks, but some state things that did not happen, and nothing scores that or how well a sentence reads.
