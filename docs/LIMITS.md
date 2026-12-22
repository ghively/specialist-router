# specialist-router: scope, limits and what has not been tested

Moved out of the README so it can stay short. Nothing here is hidden: this is the full list.

## What was measured, with its caveats

Labels come from a hosted model and were not checked by a person, the samples are small, and **the test sets and results are not
published**, so these numbers cannot be checked from this repository.

- Prose written by the 9B: 67% of 450 sampled claims (75 entries) were supported by their page.
- Picked sentences instead: 96% of 268 picks (75 entries) were supported. Copying makes support near-automatic. Usefulness is the
  hard part: only 51% of those picks were useful.
- With the 9B's score as the gate, on 60 other entries: 98 of 114 released lines were useful at a cut of 0.9, and 50 of 54 at 0.95.
  The pipeline uses 0.95, chosen after seeing both, so read that figure as optimistic.
- The subject check was measured separately. Its 0.8 cut for "when to use" was also chosen after seeing the labels.
- The chain with the optional small judge has had no end-to-end test on fresh entries.
- Whether the chain beats one large model working alone has not been tested.

## What the chain does not guard against

- The chain notes "possible injection" on a page that reads like instructions to a model. The note is kept in
  `results.jsonl` for a person to read. No step acts on it, so such a page is not held back.

