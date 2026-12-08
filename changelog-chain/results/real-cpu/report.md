# Results: 300 config changes, 612 tickets

Run 2026-12-05 03:56 UTC. Models: reader = `qwen2.5:3b`, writer = `llama3.2:3b`, large = `large-claude`.

> **Large model: a large Claude model, answering without API calls.** Every large-model prompt was queued and answered by a large Claude model without the answer key, and the run replays those answers from `stand-in/answers-*.jsonl`. Accuracy is measured. Cost is worked out: tokens are estimated as characters / 4 plus 150 reasoning tokens per answer, priced at the published API rates in the config. Large-model seconds use an assumed API speed (1.2 s per call, 3,000 prompt and 70 output tokens a second), not a timer. The chain's own large-model calls are priced and timed by the same method. The exact model ID and harness were not recorded, the prompts were answered in batches sharing one context rather than as independent calls, and keeping the answer key out of reach was by instruction only. The small models are real and ran on a 4-core CPU, timed.

| | Classic only (no LLM) | Small-model chain | One large model (stand-in) |
|---|---|---|---|
| Ticket picked right | 70.0% | 91.3% | 89.7% |
| Kind named right | 95.0% | 100.0% | 100.0% |
| Both right | 69.3% | 91.3% | 89.7% |
| Ticket right, hard tickets | 63.2% | 85.3% | 80.9% |
| Ticket right, changes with no ticket | 30.0% | 83.3% | 96.7% |
| Ticket right, first 100 (cold start) | 50.0% | 86.0% | 88.0% |
| Sentence passes every check | 100.0% | 100.0% | 99.7% |
| Secrets or emails leaked into the log | 0 | 0 | 0 |
| Right when it said sure (no large model) | 100.0% (of 78) | 95.2% (of 126) | n/a |
| Changes that called the large model | 0.0% | 58.3% | 100.0% |
| ... in the second half | 0.0% | 33.3% | 100.0% |
| Large-model calls | 0 | 177 | 300 |
| Small-model calls | 0 | 637 | 0 |
| Cost per 1,000 changes | $0.0000 | $2.97 | $8.02 |
| Typical seconds per change, ticket reading not counted (large-model part assumed) | 0.0 | 7.15 | 4.17 |
| Slowest 5%, seconds, ticket reading not counted (large-model part assumed) | 0.0 | 14.76 | 4.38 |
| Typical seconds per change, ticket reading counted (large-model part assumed) | 0.0 | 11.91 | 4.17 |
| Slowest 5%, seconds, ticket reading counted (large-model part assumed) | 0.0 | 33.42 | 4.38 |

## Where the small chain loses

- **Changes that have no ticket:** chain 83.3%, large 96.7% (13.3 points behind).
- **Ticket, first 100 changes (cold start):** chain 86.0%, large 88.0% (2.0 points behind).
- **Slowest 5% of changes (seconds, ticket reading counted):** chain 33.42 s, large 4.38 s.
- **Slowest 5% of changes (seconds, ticket reading not counted):** chain 14.76 s, large 4.38 s.
- **Typical change (seconds, ticket reading counted):** chain 11.91 s, large 4.17 s.
- **Typical change (seconds, ticket reading not counted):** chain 7.15 s, large 4.17 s.

## Learning over time (chain)

| Changes | Ticket right | Called large model | Cost per 100 |
|---|---|---|---|
| 1-50 | 82.0% | 100.0% | $0.55 |
| 51-100 | 90.0% | 100.0% | $0.51 |
| 101-150 | 94.0% | 50.0% | $0.24 |
| 151-200 | 92.0% | 38.0% | $0.18 |
| 201-250 | 98.0% | 30.0% | $0.15 |
| 251-300 | 92.0% | 32.0% | $0.16 |

## Kinds that earned trust (30 suggestions in a row approved without an edit)

The run only counts this. Nothing skips review yet: that stage is a design, not built.

- None yet.
- Still needs a person: Scaling (replicas, CPU, memory), Feature flag or rollout, Image version bump, Timeout or retry tuning, Access granted or removed, Network allow-list or port, Secret or credential rotated, Alert threshold, DNS record, TLS certificate renewal.

Estimated from the second half of the run: how often each kind's "sure" answer was right, and how many changes it would take, on average, to string together the bar.

| Kind | Share of changes | Chain was sure | Right when sure | Expected changes to earn trust |
|---|---|---|---|---|
| Image version bump | 10.7% | 81.2% | 100.0% | 346 |
| Scaling (replicas, CPU, memory) | 18.0% | 85.2% | 95.7% | 419 |
| Access granted or removed | 10.7% | 56.2% | 100.0% | 500 |
| Feature flag or rollout | 28.0% | 47.6% | 95.0% | 549 |
| TLS certificate renewal | 4.7% | 100.0% | 100.0% | 643 |
| Alert threshold | 4.7% | 85.7% | 100.0% | 750 |
| Timeout or retry tuning | 8.0% | 83.3% | 90.0% | 3,388 |
| Secret or credential rotated | 3.3% | 100.0% | 80.0% | 121,019 |
| Network allow-list or port | 9.3% | 42.9% | 66.7% | 14,361,135 |
| DNS record | 2.7% | 50.0% | 100.0% | too few sure answers to say |

