# The change-log chain

[Index](INDEX.md) · [Catalog chain](catalog-chain.md) · [Side by side](compare.md) · [Glossary](glossary.md)

Code: [`changelog-chain/`](../changelog-chain/README.md). All of its data is synthetic.

## What it is for

Every change to a repository of service config becomes one plain sentence in a change log, tied to the ticket that asked for
it. The question it tests: can small models and classic ones do most of that, calling a large model only when needed?

## Data flow

```
 git commit ──> find change ──> mask secrets ──> classic models: kind? ticket?
                                      ▲                │
                 tickets ──> small reader (once each)  ├── sure ───────────────┐
                                                       └── unsure ──> large ───┤
                                                                               ▼
                              change log <── leak check <── checks <── small writer
                                  │                           │ fail twice
                                  │                           └──> large model, then a template
                                  ▼
                       a person corrects a row ──> classic models learn
```

| Stage | Who | Gets | Adds | If its check fails |
|---|---|---|---|---|
| find the change | rules | git commits | which keys changed, old and new values | |
| mask | rules | the change | secrets and emails replaced | checked again before writing |
| read tickets | small model (3B) | one ticket | service, kind, key, value; cached | retry, then large model, then no fields |
| name the kind | naive Bayes | the change | a set of plausible kinds | large model picks from the set |
| pick the ticket | logistic ranker | change, open tickets, the reader's fields | a set of plausible tickets, including "none" | large model picks from at most 6 |
| write | second small model (3B) | the masked change only | one sentence | retry with the reason, then large model, then a template |
| leak check | rules | the sentence | permission to write | template sentence instead |
| learn | classic models | a person's correction | updated models | |

**How it decides it is sure:** conformal prediction. It records how surprised the model was on past labelled changes and keeps
every answer that would not be more surprising than most of those. One answer left means act alone; several means ask.

Step-by-step detail is in [`changelog-chain/docs/DESIGN.md`](../changelog-chain/docs/DESIGN.md).

## The models

| Job | Model in the recorded run |
|---|---|
| name the kind, rank tickets | naive Bayes and logistic regression (scikit-learn) |
| read tickets | Qwen2.5 3B (its research licence restricts commercial use) |
| write the sentence | Llama 3.2 3B |
| when unsure, and the baseline | Claude Opus, answering through a queue |

## The harness

`smchain` (`changelog-chain/src/smchain/`): `chain.py` is the chain, `checks.py` the contract each model answer must meet,
`learner.py` the classic models, `bench.py` the three-way comparison. Models and their addresses are set in
`config/chain.yaml`. It does not use the catalog chain's engine.

## What was measured

300 synthetic changes, run on a processor with no graphics card. The chain tied with one large model on picking the ticket, at
an estimated 63% less cost. The two did not get the same help: **the chain was given the right answer after every change, and
the large model got no history.** The chain was also slower, and weaker on changes that have no ticket.

| | Classic only | Chain | One large model |
|---|---|---|---|
| Right ticket | 70.0% | 91.3% | 89.7% |
| Right on changes with no ticket | 30.0% | 83.3% | 96.7% |
| Large-model calls | 0 | 177 | 300 |
| Estimated cost per 1,000 changes | $0.00 | $2.97 | $8.02 |
| Typical seconds per change | 0.0 | 11.9 | 4.2 (assumed) |

Read the accuracy as a tie: the gap is about five changes. Cost is worked out from token estimates (characters / 4 plus a
reasoning allowance) at the prices configured for the large model, not billed; the large model was Claude Opus answering through a queue,
and its exact version was not recorded. Its speed is assumed, not timed. A cheaper hosted model
alone was not tried. Full numbers and limits: [the folder's README](../changelog-chain/README.md#results). To replay these numbers from the committed
answers (no models or key): `scripts/rerun_real.sh replay` in `changelog-chain/`.

**Note on a later rerun.** A rerun that measured the large model's tokens gave 90.3% each and 74% less cost. Its per-call files are
not in this repository, so those two numbers cannot be checked here. The table above is what the committed files prove.

## Running it

- `smchain demo` (from `changelog-chain/`, no models or key): **a simulation**. It uses simulated language models with assumed
  error rates, so its numbers (chain and large model both 88.1% on 581 changes, $2.08 against $7.94 per 1,000) differ from the
  real-run headline above.
- `scripts/rerun_real.sh replay`: replays the real run from its committed answers and fails if any number differs. CI runs
  it with the package versions the run used (`constraints-real-run.txt`).
- `sha256sum -c results/real-cpu/checksums.sha256`: checks the committed result files. The model files and data have their own
  sums, which need the models downloaded and the data generated first ([REAL-RUN.md](../changelog-chain/docs/REAL-RUN.md)).

## What it cannot do

- Catch a sentence that passes every check and is still wrong; some do.
- Recognise "no ticket" as well as the large model does.
- Skip human review: the trust stages are designed, only the first is built.
