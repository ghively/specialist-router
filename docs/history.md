# History: the earlier design, which wrote prose (sections 1 to 10)

Written 2026-12-06. **None of this describes the chain in use**; for that see [findings.md](findings.md). It is kept because it
records what failed and why. The test sets, labels and result files behind these numbers are not published, and labels come from a
hosted model with no check by a person.

## 1. The job and the rules it runs under

The target is an encyclopedia of about 9,660 small-model entries. About 7,000 have a written guide that a release check held back,
and about 2,000 have no guide at all. A paid cloud job keeps the encyclopedia current but cannot catch up on that backlog. This
chain tries to do the catch-up work locally, then hand only what it cannot prove to the paid job.

Rules that shaped every choice:

- **Runtime is local.** Hosted models produced labels, used to test the chain and to fit the gate's weights and cut-offs. No checker or
  language model was trained on them. Nothing hosted runs in the chain or its upkeep.
- **Code before models.** If a parser, an API or a formula answers it, no model is asked.
- **Every step gets only the evidence it needs.** Passing a whole page to every step was the first big mistake (section 5).
- **Every released sentence must be provable.** A sentence is released only if it is supported by its source, is worth printing, and
  clears a gate whose error rate was measured on entries it never saw.
- **Fair shot for every candidate.** Read the model's own documents, use its native format, tune on a development split only, give the
  baseline the same effort.
- **Self-checking.** `ops/maintain.py` damages released claims in known ways and switches the gate off if it passes them. It works only
  with this design's fitted weights; no script here schedules it, and the chain in use has no self-check.

## 2. How knowledge flows

One entry goes in; zero or more checked sentences come out. Boxes are steps; each says what it receives and what it passes on.

```
queue ──► fetch ──► parse ─┬─► FACTS  ────────────────────────┐
(unwritten and held         │   (size, licence, dates)          │
 guides, alternating)       ├─► QUOTES (community comments) ────┤
                            └─► PROSE  (three fields) ──────────┤
                                                                ▼
                                          split into single claims
                                                                ▼
                                   judge (+ optional extra checkers)
                                                                ▼
                                       gate: release or hand on
```

### 2.1 Queue, fetch, parse (code only)

- **Queue**: the entries with no guide and the entries whose guide was held back, alternating so neither starves.
- **Fetch**: the project's own README from its model-hub or code-hosting page. Pages are cached on disk by a hash of the entry key.
- **Parse**: markdown parsing in code. Front matter, headings, install and example blocks, a "limitations" section and tables are
  separated. Table cells are kept out of prose. No model is used.

### 2.2 FACTS branch (structured values)

- Two extractors of different kinds read the page and must agree before a value is kept: a 2B structured-extraction model
  (NuExtract 2.0) and a span-labelling model (GLiNER 2.5).
- Disagreement or a missing value means no value; the field goes on to the paid queue.
- Memory footprint is estimated by code from the parameter count and precision only when the page gives none, and not at all for
  low-bit models or pages that list several sizes.
- A small rule set turns named facts into advice lines. Each advice line names the facts it came from.

### 2.3 QUOTES branch (community comments)

- Search a discussion site and a code host for the project's name. The name must match as a whole word; names of three letters or
  fewer match only the project's own tracker; common-word names need the project's context (task, family) in the text.
- A reranker orders the hits; a zero-shot tagger labels each (praise, complaint, wish, question).
- Every quote goes through a personal-data screen (Presidio plus a small toxicity classifier) at sentence level. No screen result,
  no quote.

### 2.4 PROSE branch (three written fields)

Fields: how it works, when to use it, when not to use it.

1. **Select** (reranker): the three best passages per field from the parsed page. "When not to use" is written only if the page has
   its own limitations section; the chain does not invent limits.
2. **Write** (OCC-RAG 1.7B, a small model trained to answer only from given passages): one to three complete sentences per field,
   each naming the project, each tied to the passages it was shown.
3. For held guides the existing guide text joins here instead of being written.

### 2.5 Split and check

- A propositionizer splits written text into single-claim sentences.
- **Evidence for a claim**: one shared selector (`evidence.py`) strips the front matter, cuts the page into 800-character chunks,
  ranks them by rare-word overlap with the claim, and returns up to 4,000 characters in page order. For community quotes the source is
  the quote itself. Every checker and the judge read exactly this text and nothing else.
- **Checkers** (each returns a support score): a sentence-embedding similarity, HHEM, LettuceDetect, Tamarillo, a local fine-tuned
  entailment model, and a judge.
- **Judge**: a chat model asked whether the source supports the sentence; the score is the probability of "yes".

### 2.6 Gate

A logistic combination of the members' scores, then code rules, in this order:

1. probability above a threshold that was certified on held-out entries (lower confidence bound on precision at least the target);
2. numbers in the sentence must appear in the source (set comparison);
3. a distortion rule set (dropped negation or hedge, swapped model name, wish turned into praise);
4. a usefulness rule set (hearsay, pointers, bare results and comparisons, "X is a ..." outside the how-it-works field).

Release only if all four pass. Otherwise the claim goes to the paid queue. With no certified threshold the gate releases nothing.

## 3. Models in use at the time

| Role | Model | Runs on |
|---|---|---|
| Structured extraction | NuExtract 2.0 2B (Q8) | GPU, ~2.2 GB |
| Span extraction | GLiNER 2.5 | CPU worker |
| Passage reranker, zero-shot tagger, embedder | small encoder models | CPU workers |
| Personal-data screen | Presidio + Granite Guardian HAP 38M | CPU workers |
| Prose writer | OCC-RAG 1.7B (Q4_K_M) | Apple Silicon, llama.cpp Metal |
| Judge | **Qwen3.5-9B (Q4_K_M)** since 2026-12-06; was Qwen3.5-2B | Apple Silicon, llama.cpp Metal |
| Checkers | similarity, HHEM, LettuceDetect, Tamarillo, local entailment model | CPU workers |
| Local entailment model | ModernBERT-base zero-shot, fine-tuned here on 36,548 rule-made pairs | Apple Silicon, MPS |

Placement rules learned: processor workers run as separate processes (a 6-core machine was overloaded by six checkers at once);
generative models on one GPU take turns, so one should be busy at a time; Apple Silicon was much slower than the GPU on long prompts. The
GPU is shared with another service that needs 8.6 GB on demand, so only the 2.2 GB extractor lives there permanently.

Speed of this chain at the time: about 110 to 150 entries per hour, so the 9,025 waiting entries take roughly 60 to 80 hours.

## 4. What was measured

Labels: a hosted model graded each claim for **supported** (the source states or directly entails it, no outside knowledge) and
**useful** (a sensible sentence for that field). They were not hand-verified. No person has reviewed them.

### 4.1 Quality of what the chain produced (first 270 labelled claims)

| Slice | Supported | Supported and useful |
|---|---|---|
| All | 82% | 60% |
| how it works | 90% | 70% |
| when to use | 86% | 46% |
| when not to use | 57% | 47% |
| held guides | 72% | 66% |
| locally written | 86% | 57% |

Second batch (111 claims): 68 supported, 51 useful.

### 4.2 Harness fault: checkers read the wrong text

Checkers and the judge were given the first 14,000 characters of the page, not the passages a sentence came from. A review
caught that every step must receive only what it needs. The shared evidence selector replaced it. Rescoring the same 381 labelled
claims changed ranking power by 0.04 or less for most members. The repair was real but not the main limit.

Ranking power (probability a supported claim outranks an unsupported one; 0.5 is chance):

| Member | Old hand-off | New hand-off | Held-out sources, old to new |
|---|---|---|---|
| Similarity | 0.62 | 0.66 | 0.70 to 0.72 |
| HHEM | 0.67 | 0.67 | 0.69 to 0.70 |
| LettuceDetect | 0.60 | 0.62 | 0.69 to 0.65 |
| Tamarillo | 0.73 | 0.72 | 0.80 to 0.80 |
| Judge (2B) | 0.75 | 0.75 | 0.78 to 0.83 |
| Local entailment model | none | 0.75 | 0.70 |

### 4.3 Local entailment model

Fine-tuned for one epoch on 36,548 pairs made by rules (negate, renumber, drop a hedge, add praise, swap in a foreign sentence),
no hosted labels. Rule pairs 0.961 to 0.999; all real labelled claims 0.675 to 0.769; held-out real claims 0.742 to 0.701. On all
claims it ranks about with the best existing checkers; on held-out claims training made it worse, and the table in 4.2 shows
Tamarillo (0.80) and the judge (0.83) well ahead of it.

### 4.4 Judge size

Same 381 claims, same prompt, ranking power (all, held-out sources), speed per claim on the GPU:

| Judge | All | Held-out | Seconds a claim |
|---|---|---|---|
| Qwen3.5-2B | 0.753 | 0.828 | 0.97 |
| Qwen3.5-4B | 0.785 | 0.862 | 0.40 |
| Qwen3.5-9B | 0.836 | 0.909 | 0.58 |

The 9B ranked better than the 2B (all claims 0.75 to 0.84, held-out 0.83 to 0.91). Why the 2B was the slowest per claim is not
recorded.

### 4.5 Gate

With the 9B judge and all six members, on 109 claims from entries never used in fitting: the gate released 39 claims and 37 were
supported (95%). The 95% lower confidence bound on that is 85%, below the 90% target, so the threshold was not certified. More
labels are needed. After the usefulness rules: 37 released, 36 supported, 27 supported and useful.

Best slices by probability, held-out (supported / supported and useful): top 20% 20/21 and 14/21; top third 33/35 and 25/35;
top half 51/54 and 38/54.

### 4.6 Writer comparison (same passages, labels blind to the writer)

| Writer | Sentences | Supported | Supported and useful |
|---|---|---|---|
| OCC-RAG 1.7B (in the chain) | 54 | 83% | 78% |
| Qwen3.5-9B | 108 | 93% | 71% |

The larger model is more faithful and vaguer. Sample sizes are too small to name a winner.

### 4.7 Do the extra checkers help over the judge alone

Gate fitted on development entries with different member sets, measured on the 109 held-out claims:

| Members | Ranking power | Best third right | Best third supported and useful |
|---|---|---|---|
| Judge alone | 0.879 | 33/35 | 24/35 |
| Judge + Tamarillo | 0.880 | 33/35 | 24/35 |
| Judge + local model | 0.872 | 33/35 | 25/35 |
| All six | 0.881 | 33/35 | 24/35 |
| All but local model | 0.888 | 34/35 | 26/35 |

Within noise, the extra checkers add nothing over the 9B judge. **This tests only whether five checkers beat one checker**, not
whether the whole pipeline beats a single model.

## 5. Faults found and fixed

Found by reading the models' own documents and by running them: a writer model whose 2B file would not load in llama.cpp (the 1.7B
works); the extraction template placed in the message instead of the template argument; checkers reading raw page text instead of
evidence; names that matched everyday words (three-letter names, a name that is also a common noun) producing quote noise;
footprints guessed for 1-bit and multi-size models; a judge prompt that cut the source at 9,000 characters (still present in
`llm.supported`); memory pressure when training and serving ran together; background-process detachment under a service manager.

## 6. What is not known

- **Pipeline against one model alone** is the open question. Section 8 compares only what the writer is given (selected passages
  or the whole page); the whole pipeline against one model was not tested.
- **Usefulness** is not judged by any checker (ranking power about 0.61). The usefulness rules are a stopgap.
- **Labels** come from one hosted model, not a person. Small samples, one split.
- **Held-guide path at scale** and the first steps (passage selection to writer) have not been audited line by line.
- **Commands** in guides are unchecked.

## 7. Reproducing

- `ops/export.py`, `ops/build_pairs.py`, `ops/train_checker.py`: label export and local checker training.
- `ops/rescore.py`, `ops/compare.py`: rescore labelled claims with the current hand-offs and compare members.
- `ops/judge_test.py`: try a chat model as judge on the labelled claims.
- `ops/fit_gate.py`: fit and certify the gate, regate past results.
- `ops/ablate.py`: member-set ablation.
- `ops/writer_test.py`, `ops/wholepage_test.py`: writer arms for blind comparison.
- `ops/maintain.py`: self-check with canaries for this design's gate; switches it off when unhealthy.
- Tests: `uv run python -m unittest discover -s tests` (no test talks to a real model).

The scripts above need claim and label files that are not published, so these results cannot be reproduced from this repository.

## 8. Pipeline against one model alone (writer arms, same 40 entries, labels blind to the writer)

| Arm | What the writer is given | Sentences | Supported | Supported and useful | Good sentences per entry |
|---|---|---|---|---|---|
| Chain's writer (OCC-RAG 1.7B) | 3 selected passages per field | 54 | 83% | 78% | 1.1 |
| Qwen3.5-9B | the same selected passages | 108 | 93% | 71% | 1.9 |
| Qwen3.5-9B | the first 14,000 characters of the page | 288 | 94% | 77% | 5.5 |

By field for the whole-page arm: how it works 95% supported, 82% supported and useful; when to use 96% and 76%; when not to use
88% and 69% (29 of 40 entries).

What this says:

- The quality rate per sentence barely moves between arms. **The passage-selection hand-off costs coverage, not accuracy**: the same
  9B writes about three times fewer good sentences from the selected passages than from the page, at the same rate.
- The chain's writer abstains most of the time: 1.1 good sentences per entry against 5.5.
- The 9B's failures are mostly "meta" sentences ("The passages do not state any limits ...") that it writes instead of the
  required "NONE", plus a few invented implications and evaluations presented as design purpose. The first kind is removable by code.

Caveats: the whole-page arm was graded against the full page text, the other two against the selected passages only, which is
stricter for the claims that need text outside those passages; the sample is 40 entries; the whole-page sentences have not yet been
run through the judge and gate, so their releasable share is not known.

Implication for the design: the writer should receive more of the page than three passages, and a code filter should drop meta
sentences. Whether the surrounding stages (fact extraction, community quotes, screening, rules) add value over the 9B alone was
not tested here and is still open.

## 9. Speed work, 2026-12-06

Where the time goes: on the shared GPU the 9B reads about 550 to 900 tokens a second and the judge writes one token, so the work is
reading, not generating. An entry needs roughly 32,000 tokens read (about 12,000 for three writer calls on an unwritten entry,
about 20,000 for judging 17 claims), which caps the 9B on a 12 GB card near 80 entries an hour.

- **MTP and speculative decoding** speed up generating text, which this chain barely does. Neither the 9B file nor the E4B file has
  built-in MTP heads; E4B uses a separate assistant model. Not pursued.
- **Gemma 4 E4B** needed a right-sized entry in the model swapper (its stock entry asks for a 393k context and cannot load beside
  the 2.2 GB extractor; the first test measured that setup fault, not the model). With a 16K context and its assistant model:
  - as judge on the 381 labelled claims: ranking power 0.807 (held-out sources 0.904) at 1.54 s a claim, against the 9B's 0.834
    (0.906) at 1.11 s through the same server;
  - as writer on the same 40 entries as section 8, graded blind: 97% supported, 78% supported and useful, 5.4 good sentences an
    entry, against the 9B's 94%, 77% and 5.5. On par for writing, not faster as a judge.
- **Judge evidence length** (9B, same labels): 4,000 characters 0.834 (held-out 0.906) at 1.11 s; 2,500 characters 0.823 (0.902) at
  1.05 s; 1,500 characters 0.805 (0.897) at 0.79 s. 2,500 was chosen.
- **Placement**: the 9B runs on the GPU through the model swapper, in the same swap group as the other model that lives there,
  so each loads on demand and evicts the other. Both were tested answering in turn. On Apple Silicon the same chain ran at 37 entries an
  hour; on the GPU with 2,500-character evidence it ran at 117 an hour, about 3 days for 9,025 entries.
- **One model for writing and judging**: two different models in one swap group would evict each other on every call.

## 10. Go/no-go on the live chain, 2026-12-06

Labelled 450 claims (75 entries, 6 each, random) from 170 live-run entries, blind, by three Sonnet agents (hosted-model labels, not hand-checked). Judge-only gate refit on them.

- Supported: 301/450 (67%); the earlier first-output figure was 82%. Supported and useful is lower still.
- Held-out (102 claims): threshold 0.84 releases 54, 46 right = 85%, 95% lower bound 75%. The bar is 90% with 95% confidence: **not met**.
- After the rules filter: 52 released, 45 supported, 29 supported and useful (56%).
- Verdict: **no-go**. Nothing is released. Whole-page prose is less faithful than the earlier first-output sample, and usefulness is not caught by the judge.
- Caveats: one labeller per sheet, one agent read only the start of long pages; the sample is small.

### 10.1 What separates good claims from bad (same 450 labels)

- By field, supported: how_it_works 76%, when_to_use 73%, **when_not_to_use 40%**. The writer invents limitations.
- Stub sentences ("X is a repo.", "X is heavy.") make up much of the rest. They are circular or not on the page.
- Rule filters (at least 5 content words beyond the name, at least 80% of those words on the page, drop when_not_to_use) lift supported to 84-87%, keeping 107 of 450. Supported and useful stays near 50% whatever the filter. None reaches 90% with confidence.
- Sheet 0's labeller read only the start of long pages and marked fewer claims supported (55% against 70% and 75%), so labels are noisy.
- Conclusion: composing sentences with the 9B does not clear the bar. The untried route is the design's own principle, quote do not compose: pick sentences from the page by number, so supported is true by construction, and spend the models on choosing useful ones.
