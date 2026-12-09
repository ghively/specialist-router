# Findings: what was measured on the chain in use

Written 2026-12-06 and 2026-12-07. Sections 11 and 12 describe the chain in [`pipelines/extractive.toml`](../pipelines/extractive.toml).
Sections 1 to 10, about the earlier design that wrote prose, are in [history.md](history.md).

Read these first:

- **The test sets, labels, scores and result files are not published.** No number here can be checked from this repository.
- Labels come from a hosted model. No person checked them. Samples are small, so read the numbers as direction, not proof.
- **Whether this chain beats one large model working alone has not been tested.**
- A copied sentence is supported by its page almost by construction. The hard part, and the number to watch, is whether it is useful.

## 11. Quote-picking writer, 2026-12-06 (the chain that replaced section 8's)

Change: the 9B no longer writes. Code lists the page's whole prose sentences (`write.candidates`); the 9B returns sentence numbers per field (`write.pick`); the text is copied. A second 9B call scores each pick yes/no for "good standalone line for this field" (`write.useful_score`, probability of yes). A claim is released when that score is at least `min_score` (pipelines/extractive.toml). Dropped from this pipeline: community quotes, held-guide re-check, splitter, judge-for-support.

Measured:
- Speed: about 900 entries per hour (4 s each), against 115 an hour. The whole backlog is about 10 hours.
- Picks, 75 entries, 268 claims, blind labels: 96% supported (composed text: 67%), 51% useful.
- Use score on those picks (threshold chosen on the same labels): at 0.9, 88% useful; at 0.95, 90%.
- Final test, entries the threshold did not see (60 entries, 114 claims released at 0.9, three Sonnet labellers): supported 112/114 = 98% (95% lower bound 94.6%, bar 90%: met). Supported and useful 98/114 = 86% (lower bound 79.5%). At 0.95: 54/54 supported, 50/54 = 93% useful (lower bound 84%).
- Chosen: 0.95, after seeing the results at both 0.9 and 0.95, so the 0.95 figures are optimistic. This test used the 9B's score,
  not the small judge of section 12.1. By the original definition (right = supported) the bar is met. On the stricter supported-and-useful reading the lower bound is still about 84%, so that part is not certified.
- Weak spots: `when_to_use` (76% useful), sentences with a dangling "It"/"This", results claims.
- Not covered: community quotes, command checks, held guides' original prose; labels are hosted-model labels, not hand-checked.

### 11.1 Speed notes, 2026-12-06 evening

- The chain runs stage by stage over each batch of 30. The GLiNER stage (the second fact reader) did not overlap the GPU stages and took the most time, so it was removed from this run: about 1,470 entries per hour without it, 600 with it. Released claims do not depend on it. The agreed facts (licence, parameters, release date) did: with one reader nothing the extractor said was
  kept, and no separate pass was written. The extractor stage has since been removed from this chain, which now takes the licence from page
  metadata only. The speeds here were measured with that stage in.
- GLiNER on the GPU through the MPS backend was slower than on the CPU and gave different results: not used.
- A second 9B on the same machine for the usefulness scores slowed GLiNER (same chip) and the whole chain: removed.
- One huge page kept a single-request worker busy for minutes: input is capped, workers answer "busy" after 30 s, and callers time out and try another copy.
- Fetching waited on a dead IPv6 route: IPv4 is tried first, 15 s timeout.

## 12. Small usefulness judge and subject check, 2026-12-07

### 12.1 Small judge (`ops/distill.py`)

ModernBERT-base trained on 37,943 of the 9B's own usefulness scores (field, project name, sentence in), two epochs on a GPU (MPS backend).
Entries used for any labelled test were left out of training.

| Labelled set | Ranking power, small | Ranking power, 9B |
|---|---|---|
| 268 unfiltered picks | 0.823 | 0.818 |
| 114 picks the 9B scored high | 0.635 | 0.658 |

Releasing as many sentences as the 9B would: 28 of 29 useful (9B: 26), and 49 of 54 (9B: 50). Speed: 152 sentences a second on
the GPU (MPS backend), 63 on the same machine's processor, against about one a second for the 9B. As good as the 9B within the noise of these samples.
Optional, as the lane `useful` with cut 0.92 (`lanes.example.json` leaves it out because the weights are not shipped), which releases the same share as the 9B's 0.95 on 1,745 sentences it never saw. At
that cut: 33 of 35 useful on the unfiltered picks (9B: 26 of 29) and 56 of 63 on the high-scored ones (9B: 50 of 54). Only 70% of
what it releases would also have been released by the 9B, so **spot-check the next run's output before publishing it**. The chain with this judge has had no end-to-end test on fresh entries.

### 12.2 Subject check (`write.subject_score`, `ops/subject_test.py`)

The 9B sees the headings above a sentence and the lines around it and says whether it is about this project. Cut-off 0.5 was fixed
on 607 older labels (only 19 wrong) before the new ones were made. Test: 300 random released `when_to_use` and `when_not_to_use`
lines, three Sonnet labellers (hosted-model labels, not hand-checked). The table's rows cover 299 lines; the other one is not accounted for.

| Field | Check | Lines | Supported | Supported and useful |
|---|---|---|---|---|
| when_to_use | none | 232 | 91.8% | 80.2% |
| when_to_use | 0.5 | 213 | 95.8% (lower bound 92.2%) | 85.0% |
| when_to_use | 0.8 | 170 | 98.2% | 89.4% |
| when_not_to_use | none | 67 | 100% | 97.0% |
| when_not_to_use | 0.5 | 65 | 100% (lower bound 94.4%) | 98.5% |

At 0.5 it removed 10 of 19 wrong lines and 11 good ones. The 0.8 row was picked out after seeing these labels, so read it as
optimistic. **The pipeline uses 0.8 for `when_to_use` anyway** (0.5 for `when_not_to_use`). Of all 1,601 released lines in the two fields, 1,488 pass at 0.5.
