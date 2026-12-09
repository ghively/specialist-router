# Design: a team of small specialists that catches a model encyclopedia up

> **Historical.** This is the plan from before anything was measured. What was built is in the [README](../README.md) and
> [findings](findings.md), sections 11 and 12.

Status: **revision 2, 2026-12-05, awaiting review. Nothing here is chosen because it was benchmarked**, except where a row says "measured".
Revision 1 was drawn from the parts of the library that were searched, and missed whole groups such as open decision models.
Revision 2 follows a sweep of all 641 categories and 9,660 entries: roughly 57 marked use and 97 maybe across eight review reports, which are not published. The reports rest on
entry text, which is cut short in places. Official pages were checked only for candidates marked ✔ (page reachable and licence read; nothing loaded).

## The goal

The encyclopedia has about 9,660 entries. A paid daily job keeps it current, but the backlog is far bigger than that job:

| Gap | Entries |
|---|---|
| Written guides held back by the release check | 6,998 |
| No written guide at all | about 2,000 |
| No link to a community discussion | about 4,800 |
| No parameter count | about 3,300 (only 96 of these have a model-hub page) |
| No memory footprint / release date / licence | about 1,060 / 470 / 60 |

The local team does as much of this as it can prove it does well, and hands the rest to the paid job. It does not replace that job.

## Principles

1. **Code before models.** If an API, a parser or a formula answers it, no model is asked.
2. **Quote, do not compose.** Fields are filled by picking text out of the source. A writer model is used only for connecting prose.
3. **Small and different beats big.** Under 4B, with members that fail in different ways.
4. **Every seat can abstain.** An unsure answer goes on to the next stage, and finally to the paid queue.
5. **No seat without a test.** Each has a pass mark set before it is measured, and a fallback.
6. **Know where each label came from.** The existing guides and verdicts were produced by hosted
   models; check the provider's terms before training anything on them (Anthropic's bar training competing models without approval).

## The chain

```mermaid
flowchart TD
  P[0 Planner] --> F[2 Fetch]
  D[1 Discovery and name index] --> F
  F --> S[3 Parse and check commands] --> G[4 Screen] --> R[5 Resolve]
  R --> X[6 Facts]
  R --> C[7 Category]
  R --> V[8 Community]
  V --> U[8e Publication screen]
  X --> E[9a Evidence: pick sentences by number]
  U --> E
  E --> Q1[template and quotes: default output]
  E --> W[9b Writer: only where quotes cannot do it]
  W --> K[10 Locate, gate, check, judge]
  Q1 --> K
  K --> T{11 Calibrated gate and veto}
  T -->|confident| L[Release queue, sampled spot check]
  T -->|unsure| M[Paid job queue]
  L --> H[12 Relations, data health, drift]
```

## Seats

"New" marks what revision 2 adds. A seat with several candidates is decided by a test, not by this table.

| # | Seat | First choice | Candidates to test | New in revision 2 | Runs on |
|---|---|---|---|---|---|
| 0 | Planner | queries over the catalog | DuckDB | entry type decides which orders exist: a library has no parameter count; "not applicable" differs from "missing" | CPU |
| 1 | Discovery | hub and repository APIs | | **name-mention index** over every name and alias (pyahocorasick, BSD ✔): community links, missing parents, wrong-variant comments | CPU |
| 2 | Fetch | raw README | trafilatura, MinerU-HTML | pin the source revision with every quote; a changed revision reopens the work | CPU |
| 3 | Parse | markdown-it, front matter | CRF section tagger | **command check**: parse install and example blocks (tree-sitter-bash), require the entry's own package or model id, hold risky commands | CPU |
| 4 | Screen | rules, Lingua | prompt-guard flag | judge language per section, not per page; translation may locate text but never replaces a quote | CPU |
| 5 | Resolve | URL rules, RapidFuzz, Splink, MinHash | fuzzy hashing | same-repository consistency: entries sharing a repository must not disagree on licence or size | CPU |
| 6 | Facts | metadata, rules, two unlike extractors | GLiNER2.5, NuExtract, an abstaining span reader, ZeroMem auditor (4B ✔) | **read file headers** for size (hf-mem method ✔); footprint rules for adapters, multi-part and mixture models; **licence in scoped slots** (code, weights, base model); grammar-constrained output with explicit "unsure" | CPU, GPU |
| 7 | Category | classifier on categorised entries | reranker as label scorer, GLiClass v4 edge (✔), decision model | neighbour vote over lineage and shared links | CPU |
| 8a-b | Find and rank talk | search and issue APIs, reranker | | queries built from aliases | CPU |
| 8c | Tag talk | zero-shot classifier | decision model asked several questions at once; skweak to combine cue rules and models | sarcasm and self-promotion veto | CPU |
| 8e | **Publication screen** (new) | Presidio (✔) and secret rules | Granite Guardian HAP 38M (✔) | quoted comments and snippets lose personal data and abuse before release | CPU |
| 9a | Evidence | BM25 and reranker pick passages | VerbatimRAG (✔), OpenProvence (✔) pick sentences | **models return sentence numbers; code copies the text**, so a quote cannot be altered | CPU |
| 9b | Write | none by default: template and quotes | OCC-RAG 1.7B, Pleias-RAG, Qwen3.5-2B | writing is the exception; its output replaces the template only if it passes. n-gram drafting for speed | GPU |
| 9c | Advice | rules over named facts | Datalog (Souffle ✔) or plain code | every advice line names the facts it came from | CPU |
| 10pre | Distortion rules | cue rules | medspaCy ConText for scope (✔), Vale rule files, fastcoref for pronouns (✔) | unsupported superlatives are caught | CPU |
| 10a | Free gates | numbers and names present | | **normalise numbers, units and dates** first; locate each claim's best source sentence (BM25, small late-interaction model) | CPU |
| 10b | Checkers | LettuceDetect, HHEM, Tamarillo | MiniCheck, Horizon, HalluGuard, a three-class entailment model | "contradicts" separated from "unsupported" | CPU, GPU |
| 10c | **Judge** | decided by test | Laya 421M, JevK5 Lite 437M, hs-decide-1-flash 0.8B, Kev 0.8B, d1-omni 600M, d3-lite, strands-decider 2B (first three and d1-omni ✔); Qwen3.5-2B baseline | decision models in place of a chat model; the same seat can be tried for 7, 8c and 9a | CPU, GPU |
| 11 | Gate | calibrated logistic | EBM, LightGBM, TabICL v2 as challengers | anomaly veto on implausible values (isolation forest) | CPU |
| 11b | **Release monitor** (new) | sampled hand check | ppi_py or GLIDE to estimate the released error rate from a small sample | drift watch on rejections and abstentions | CPU |
| 12 | Relations and health | lineage, NetworkX, Pandera, cleanlab | truthdiscovery package for conflicting values | licence conflicts along the parent chain go to a person | CPU |

After reading the tools' own documents: **truthdiscovery** (GPL-3.0, untouched since 2023) and **skweak**
(unmaintained) are dropped; plain code replaces the rule engine and the style linter in rows 9c and 10pre; GLIDE is preferred to ppi_py
(its licence header still needs confirming); Splink, DuckDB and medSpaCy wait until a measured need. GLIDE and ppi_py are not in the library.

## Licence and safety flags

- Do not use: YAKE (AGPL-3.0, removed from this design), Provence and ReaderLM-v2 (non-commercial), SPLADE and fastText language ID (non-commercial).
- Custom terms to read first: d1-omni (LFM licence).
- Ships its own model code, to be read before it is run: d1-omni, d3, VerbatimRAG, OpenProvence, HHEM.
- Not yet verified: Interlock (command risk scorer); the hf-mem repository the catalog links has almost no users, so reimplement or find the original.
- Decision models and the encoder checkers may share a base model (ModernBERT): count their agreement as weaker evidence.

## How each seat is decided

### A fair shot for every candidate

1. Read its official card and linked documents first, and write down its setup recipe.
2. Use its own input format, recommended precision, settings and long-document method. No shared generic prompt.
3. Reproduce one documented example before any measurement. If it cannot be reproduced, it is a setup problem to solve, not a result.
4. Tune what the authors say can be tuned (prompt wording, thresholds, how scores over pieces are combined, calibration, fine-tuning
   where offered) on a development split only. Report on held-out sources it was never tuned on.
5. Every candidate, including the baseline, gets the same tuning effort and the same cases. Settings and versions are recorded.
6. A candidate that cannot be set up as documented is reported as "not tested", with the reason, never as a failure.


Pass marks are set before measuring, on hand-labelled cases. A seat that fails stays empty and its work goes to the paid job.

| Test set | Decides | Pass mark |
|---|---|---|
| Claims against sources, held out by source | 10b, 10c, 11 | the stack releases a larger share at 90% precision than the current baseline, with no more unsupported claims passing |
| Distortions made by rule (dropped negation or hedge, swapped model name, wish turned into praise), hand-checked | 9a, 10pre, 10c | catches at least 90%, false alarms at most 10% |
| Facts read by hand from source pages | 6 | at least 95% of filled values right |
| Entries with known categories | 7 | the first choice is right at least 80% of the time on what it does not abstain on |
| Comments tagged by hand | 8c, 8e | praise never assigned to a wish or complaint in more than 5%; no personal data passes |
| Retrieval cases with marked answer sentences | 9a | the answer sentence is in the top three at least 90% of the time |

## Spreading the load

| Where | Members | Reason |
|---|---|---|
| Processor workers, one per model, in parallel | parsers, linkage, rules, extractors, rerankers, embedders, small decision models, claim checkers | Measured: separate processes really run side by side; a 6-core machine was overloaded by six checkers |
| 12 GB GPU | NuExtract-2.0-2B, the writer, the larger judge candidates | Measured: models on one GPU take turns, so one generative model should be busy at a time |
| Second machine with 32 GB of shared memory | writer, second-opinion judge, more processor workers | Measured: much slower than the GPU on long prompts; use for short ones |

Batches go through one stage at a time, so a generative model is loaded once and drained.

## What I expect to fail

- **Free writing** beyond short cited sentences. Quoted and structured fields come first.
- **"When to use" advice** that needs judgement no source states. It goes to the paid job.
- **Subtle distortion.** Earlier tests caught it poorly with both small checkers and larger models; the additions above are untested.
- **Too many seats.** Each adds load and upkeep. A seat that does not improve a measured result is removed.

## Order of work, after review

1. Build the hand-labelled test sets; generate the distortion cases by rule.
2. Seats that need no model: name index, command check, headers and footprint rules, licence slots, value normaliser, consistency queries.
3. Load each model candidate on its machine and send it one request; drop those that do not load.
4. Judge, checker and gate tests; then evidence selection; then category and comment tagging.
5. Run end to end on 50 entries with timings, then as a service.
