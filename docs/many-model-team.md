# The many-model team: the idea, the data flow and what happened

The aim: use as many models under 4B as possible, each with one job, spread across modest hardware for speed, instead of one
large generalist. Dates are 2026. **The test sets and labels behind every number here are not published**, and labels came from
AI models, not people, so treat the numbers as direction, not proof.

## 1. The research team (5 December): nine models on one 12 GB card

Nine models were loaded together, peaking at 10.6 GB: Qwen3.5-4B, NuExtract 2.0 2B, LFM2-350M-Extract, bge-small, a MiniLM
reranker, HHEM-2.1, LettuceDetect, a Tamarillo guard and a prompt-injection guard.

Not all nine took part in the claim-checking score. On 180 real statements (ranking score, 1.0 is perfect):

| Checker | Score |
|---|---|
| Qwen3.6-35B alone | 0.907 |
| The team plus a 9B and its reasoning pass (combined from saved scores) | 0.890 |
| Qwen4-35B alone | 0.880 |
| **Team run live: the 4B, three small checkers, embeddings and word features** | **0.877** |
| Qwen3.5-9B alone | 0.875 |
| Qwen3.5-4B alone | 0.844 |

So a team built around a 4B did about as well as much larger single models, and better than the 4B alone. With about 240
labelled statements in all, gaps of a few hundredths mean little. Writing, and the chain end to end, were not tested.

## 2. The first built chain (5 December): about a dozen models

One catalog entry travels through as a record. Each step reads what it needs and adds its result.

```
                      catalog entry
                           |
                   download project page ............. code
                           |
                   split into passages ............... code
                           |
        +------------------+-------------------+
        v                  v                   v
     FACTS              QUOTES              WRITING
   NuExtract 2B     search forums (code)  reranker picks 3 passages
   GLiNER 2.5       reranker, tagger,     per question
        |           privacy screen             |
   keep only             |                OCC-RAG 1.7B writes from
   what both             |                those passages only
   agree on              |                     |
        |                |                splitter: one claim each
        |                |                     |
        |                |                six scorers: bge-small, HHEM,
        |                |                LettuceDetect, Tamarillo,
        |                |                a locally tuned checker,
        |                |                a 2B judge
        |                |                     |
        |                |                gate: combined score + rules
        |                |                pass, or hold for the paid job
        +----------------+---------------------+
                      results file
```

What each hand-off carries, for the writing branch:

| Step | Gets | Adds |
|---|---|---|
| Reranker | all passages and one question | the three most relevant |
| Writer | only those three | one to three sentences |
| Splitter | one sentence | single claims |
| Each scorer | one claim and its source passages | one score |
| Gate | the scores | release or hold |

Rule: **each model gets only what its job needs**, never the whole record. Facts and quotes did not pass through the six
scorers. The gate's cut-off was never certified accurate enough to release on its own.

A trimmed form without the separate scorers is still at [`pipelines/encyclopedia.toml`](../pipelines/encyclopedia.toml).

## 3. Why it changed (6 December)

1. **The writing was the weak point.** Too much of it was unsupported, or true and not worth printing
   ([history.md](history.md)). Checkers cannot make a dull sentence useful.
2. **With a 9B as judge, the other five scorers added almost nothing** (ranking 0.879 alone, 0.881 with all six, on 109
   claims). This does **not** show the same for a small judge: with the 2B, 4B and research team above, the extra members
   had more to add.
3. **Copying sentences** instead of writing made most support checking unnecessary, and the 9B took over what was left.
4. **Speed:** about 900 entries an hour against 115 before ([findings.md](findings.md) section 11).

## 4. The chain in use now

```
entry -> fetch page -> licence and size (code) -> 9B picks sentence numbers -> 9B or small classifier judges
      -> drop low scores (code) -> 9B: is it about this project? -> release check: words on the page (code) -> catalog
```

One 9B does nearly all the model work. Of the research team's nine models, none has a part in a released sentence. This
drifted from the aim at the top of this page.

## 5. Open: giving small models jobs again

Not designed or built. The idea to test: keep copying sentences, give picking, usefulness and subject checking each to
a model under 4B, and compare with the single 9B on the same entries for usefulness and speed. A member stays only if it
earns its place. A comparison with one large model is also still missing.
