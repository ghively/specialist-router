# Results: 581 config changes, 612 tickets

Run 2026-12-05 00:16 UTC. Models: reader = `qwen2.5:3b`, writer = `llama3.2:3b`, large = `claude-opus-5-5`.

> **Simulated language models.** The classic models, checks, masking and escalation logic ran for real. Every language-model answer came from `config/sim.yaml`, whose error rates are assumptions. Treat the classic column as measured and the chain and large columns as a dry run of the method, not as evidence about any real model. Run with `mode: real` for real numbers.

| | Classic only (no LLM) | Small-model chain | One large model |
|---|---|---|---|
| Ticket picked right | 76.2% | 88.1% | 88.1% |
| Kind named right | 97.4% | 99.8% | 98.1% |
| Both right | 75.9% | 87.9% | 86.8% |
| Ticket right, hard tickets | 69.3% | 83.5% | 79.5% |
| Ticket right, changes with no ticket | 47.1% | 63.2% | 73.5% |
| Ticket right, first 100 (cold start) | 50.0% | 89.0% | 83.0% |
| Sentence passes every check | 100.0% | 100.0% | 99.1% |
| Secrets or emails leaked into the log | 0 | 0 | 0 |
| Right when it said sure (no large model) | 94.2% (of 243) | 92.0% (of 339) | n/a |
| Changes that called the large model | 0.0% | 41.6% | 100.0% |
| ... in the second half | 0.0% | 22.0% | 100.0% |
| Large-model calls | 0 | 245 | 581 |
| Small-model calls | 0 | 1278 | 0 |
| Cost per 1,000 changes | $0.0000 | $2.08 | $7.94 |
| Typical seconds per change, ticket reading not counted (simulated) | 0.0 | 2.02 | 4.12 |
| Slowest 5%, seconds, ticket reading not counted (simulated) | 0.0 | 6.6 | 4.19 |
| Typical seconds per change, ticket reading counted (simulated) | 0.0 | 5.32 | 4.12 |
| Slowest 5%, seconds, ticket reading counted (simulated) | 0.0 | 14.83 | 4.19 |

## Where the small chain loses

- **Changes that have no ticket:** chain 63.2%, large 73.5% (10.3 points behind).
- **Slowest 5% of changes (seconds, ticket reading counted):** chain 14.83 s, large 4.19 s.
- **Slowest 5% of changes (seconds, ticket reading not counted):** chain 6.6 s, large 4.19 s.
- **Typical change (seconds, ticket reading counted):** chain 5.32 s, large 4.12 s.

## Learning over time (chain)

| Changes | Ticket right | Called large model | Cost per 100 |
|---|---|---|---|
| 1-50 | 88.0% | 100.0% | $0.55 |
| 51-100 | 90.0% | 100.0% | $0.51 |
| 101-150 | 92.0% | 50.0% | $0.23 |
| 151-200 | 92.0% | 44.0% | $0.21 |
| 201-250 | 88.0% | 44.0% | $0.21 |
| 251-300 | 86.0% | 22.0% | $0.10 |
| 301-350 | 86.0% | 30.0% | $0.14 |
| 351-400 | 92.0% | 36.0% | $0.17 |
| 401-450 | 88.0% | 16.0% | $0.0824 |
| 451-500 | 86.0% | 12.0% | $0.0568 |
| 501-550 | 78.0% | 20.0% | $0.0940 |
| 551-581 | 93.5% | 16.1% | $0.0874 |

## The one knob: how sure the classic model must be (alpha)

Lower alpha means the classic model acts alone only when it is very sure, so the large model is called more.

| alpha | Ticket right | Right when it said sure | Called large model | Kinds trusted | Cost per 1,000 |
|---|---|---|---|---|---|
| 0.02 | 90.7% | 96.0% | 87.1% | 0 of 10 | $4.51 |
| 0.05 | 90.5% | 95.9% | 62.1% | 0 of 10 | $3.15 |
| 0.1 | 88.1% | 92.0% | 41.6% | 0 of 10 | $2.08 |
| 0.2 | 84.9% | 85.7% | 22.0% | 1 of 10 | $1.09 |
| 0.3 | 83.5% | 83.4% | 11.7% | 1 of 10 | $0.59 |

## Kinds that earned trust (30 suggestions in a row approved without an edit)

The run only counts this. Nothing skips review yet: that stage is a design, not built.

- None yet.
- Still needs a person: Scaling (replicas, CPU, memory), Feature flag or rollout, Image version bump, Timeout or retry tuning, Access granted or removed, Network allow-list or port, Secret or credential rotated, Alert threshold, DNS record, TLS certificate renewal.

Estimated from the second half of the run: how often each kind's "sure" answer was right, and how many changes it would take, on average, to string together the bar.

| Kind | Share of changes | Chain was sure | Right when sure | Expected changes to earn trust |
|---|---|---|---|---|
| Feature flag or rollout | 22.0% | 76.6% | 91.8% | 863 |
| Image version bump | 14.1% | 78.0% | 93.8% | 863 |
| Network allow-list or port | 9.3% | 81.5% | 95.5% | 885 |
| Access granted or removed | 9.6% | 89.3% | 92.0% | 1,630 |
| Secret or credential rotated | 3.8% | 100.0% | 90.9% | 4,786 |
| Timeout or retry tuning | 7.2% | 85.7% | 88.9% | 4,836 |
| Scaling (replicas, CPU, memory) | 23.0% | 68.7% | 84.8% | 5,846 |
| Alert threshold | 6.5% | 79.0% | 86.7% | 10,494 |
| DNS record | 2.8% | 75.0% | 83.3% | 68,855 |
| TLS certificate renewal | 1.7% | 60.0% | 100.0% | too few sure answers to say |

