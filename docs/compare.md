# The two chains side by side

[Index](INDEX.md) · [Catalog chain](catalog-chain.md) · [Change-log chain](changelog-chain.md) · [Glossary](glossary.md)

| | Catalog chain | Change-log chain |
|---|---|---|
| Output | sentences copied from a page | a sentence a model writes |
| Models | one 9B, optional small classifier | two classic models, two 3B models, one large |
| When unsure | holds back | asks the large model, with a narrowed question |
| How it knows it is unsure | a score against a fixed cut | conformal sets that update as it learns |
| Learns while running | no | yes, the classic models |
| Compared with one large model | no | yes, against Claude Opus answering through a queue |
| Data | real pages | synthetic |
| Test data published | no | yes |

## What they share

- Plain code does everything it can; models get only what their step needs.
- Every model answer is checked before use, and a missing answer never counts as a pass.

## What each could borrow

Ideas, none of them built or tested:

- The catalog chain could take the **narrowed escalation**: send only held-back picks to a large model.
- It could take **conformal cuts** in place of the fixed 0.95, which was chosen after seeing the results.
- Its comparison with one large model could reuse the change-log chain's **three-way benchmark** shape.
- The change-log chain could take **copy, do not write** where a commit message already says the change.

For the many-small-models idea itself, see [many-model-team.md](many-model-team.md).
