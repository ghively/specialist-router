# The catalog chain

[Index](INDEX.md) · [Change-log chain](changelog-chain.md) · [Side by side](compare.md) · [Glossary](glossary.md)

## What it is for

A catalog of small models has thousands of entries with no guide. This chain fills three questions for each: how it works,
when to use it and when not to. It never writes the answer. It chooses sentences from the project's own page and code copies
them, so a published line cannot say more than its source.

## Data flow

```
 queue ──> fetch ──> read ──┬──> facts ................................. licence, size, advice (code only)
                            │
                            └──> pick ──> judge ──> gate ──> subject ──> results.jsonl ──> release.py ──> released.jsonl
                                  9B      9B or     code       9B                            code
                                          small
```

One record per entry travels through. Each stage reads some fields and adds some.

| Stage | Who | Gets | Adds | If it cannot |
|---|---|---|---|---|
| queue | code | the catalog | one record per entry with no guide or a held-back guide, in turns, most used first | |
| fetch | code | the entry's links | the page text; pages under 500 characters go no further | retried next pass |
| read | code | the page | passages, licence in the page's metadata, install and example blocks | |
| facts | code | page metadata and the entry | licence; memory size estimated from parameter count; advice lines from recorded fields | left blank |
| pick | 9B | up to 70 numbered whole sentences from the first 14,000 characters | up to 3 sentence numbers per question; code copies those sentences | retried next pass |
| judge | small classifier if served, else the 9B | one sentence, the question and the project name | a usefulness score | retried next pass |
| gate | code | the score and the sentence | release, or escalate with a reason | |
| subject | 9B | the sentence with the headings and lines around it | "is it about this project?" (the two "when" questions only) | held, asked again |
| release | code ([`ops/release.py`](../ops/release.py)) | everything released | keeps only sentences whose words are on the cached page | dropped and counted |

### What the gate checks

1. The score clears its cut: 0.95 for the 9B, 0.92 for the small classifier (their scales differ).
2. The sentence does not sound stronger than its source. This matters for written text; a copied sentence passes.
3. It is not hearsay, a remark about the page itself, a result or comparison, or a bare "X is a ..." in the wrong place.

Then the subject check applies its own cuts: 0.8 for "when to use", 0.5 for "when not to use".

## The models

| Job | Model | Notes |
|---|---|---|
| pick, judge, subject | Qwen3.5-9B (4-bit) | one server can take all three jobs |
| judge, optional | ModernBERT-base trained on the 9B's own scores | much faster; weights are not in this repository |

## The harness

[`specialist_router/engine.py`](../specialist_router/engine.py) knows nothing about catalogs. It reads a pipeline file
([`pipelines/extractive.toml`](../pipelines/extractive.toml)) naming a source and stages, then:

- runs each stage after the stages it depends on, several records at a time where the stage allows;
- sends model calls to a **lane**, a named server address set in `lanes.json`, and tries the next address if one fails;
- treats a missing answer as "does not pass", never as a yes;
- marks failed records to be done again, and redoes an entry whose catalog text has changed;
- writes finished records to `results.jsonl` and timings to `speed.json`.

Running it is described in the [README](../README.md#run-it-on-your-own-catalog); the offline demo needs no models.

## What was measured

In [findings.md](findings.md). In short: copied sentences were nearly always supported, usefulness was the hard part, and the
gate trades quantity for quality. Test sets are not published and labels came from AI models, not people.

## What it cannot do

- Say anything a project's page does not say. Thin pages give nothing.
- Ask something larger when unsure: it holds the sentence back.
- Notice a page that changed after it was cached.
- It has not been compared with one large model doing the same job.
