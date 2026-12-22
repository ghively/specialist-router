# Design

One change flows through eight steps. Rules are plain code. Every model answer is checked before it is used.

| # | Step | Who | Checked by | If the check fails |
|---|---|---|---|---|
| 1 | Find the change | Rule | n/a | n/a |
| 2 | Mask secrets and emails | Rule | Leak check again before every write | Row falls back to a template sentence |
| 3 | Read each ticket into fields | Small LLM (reader) | Valid JSON, a known service and kind, values that appear in the ticket text | Retry once, then the large model, then no fields |
| 4 | Name the kind | Classic: naive Bayes | Conformal set has one kind | Large model chooses among the set |
| 5 | Pick the ticket | Classic: logistic ranker | Conformal set has one ticket | Large model chooses among up to 6 options plus "none" |
| 6 | Write the sentence | Small LLM (writer) | Names the service, states the new values, under 45 words, one line, no invented numbers, up or down words agree with a single numeric change, no leak | Retry once with the reason, then the large model, then a template |
| 7 | Escalate | Large LLM | The same checks as the step it replaces | Template or "unsure" row |
| 8 | Write and learn | Rule + classic | Final leak check; trust gate per kind | n/a |

## Step by step

**1. Find the change.** `gitsource.py` reads new commits from the config repo with `git log` and diffs each YAML file key by key. Lists report what was added and removed. A commit can touch one file; a rollout across services is several commits that share a ticket.

**2. Mask.** `mask.py` replaces anything that looks like a secret (a name such as `password`, `token` or `credentials` anywhere in the key, known token shapes, a password in a URL, and long high-entropy strings) with `[MASKED SECRET]`, and every email with a stable pseudonym such as `<person-3fa91c>`. These rules miss what they do not describe, and the check before each write reuses them. The key for the pseudonym comes from `SMCHAIN_MASK_SALT`; set it before using real data. The pseudonym is an HMAC of the address, so the same person matches across tickets and commits without the address ever reaching a model. Tickets are masked too, because people paste secrets into tickets.

**3. Read tickets.** Tickets are free text written by people. The small reader turns each one into `{service, kind, key, value}` once, when the ticket first matters, and the result is cached. The check drops any value that does not appear in the ticket text, so a model cannot invent a matching number.

**4. Name the kind.** Features are the file name, the keys, the shapes of the values (number, version, boolean, address, duration) and the commit message words, hashed into a fixed-size vector so the model never has to be rebuilt. `MultinomialNB.partial_fit` learns one label at a time.

**5. Pick the ticket.** For each open ticket the ranker builds features: word overlap, whether the service or value appears, how old the ticket is, whether the commit message names it, how well the reader's fields match, and learned word pairs (`service x word`, `key x word`) so it can learn that "checkout box" means `orders-api`. A "none" candidate competes with the tickets. `SGDClassifier(loss="log_loss")` learns from each label against the hardest wrong candidates. Before the first label it uses a hand-set prior.

**6. Write the sentence.** The writer gets the masked change, including its commit message, and nothing else. The checks in `checks.py` are the contract a sentence must meet. They do not check old values, added against removed, or the rest of the wording, so a sentence can pass and still be wrong.

**7. Escalate.** The large model is never asked to "do the job". It gets the masked change, the narrowed kinds and the narrowed tickets, and returns JSON that matches a schema (`output_config.format`). The single-large-model baseline uses the same model with the whole job in one call.

**8. Learn.** When a person types the right ticket (or `none`), `learn_from` updates both conformal records, the kind model, the ranker and the trust gate.

## Conformal prediction, in one paragraph

After each label, store `1 - p(right answer)`: how surprised the model was. To predict, find the `(1 - alpha)` quantile of the stored surprises, and keep every answer whose surprise would be at most that. This targets the right answer being in the set `1 - alpha` of the time. The usual guarantee needs a fixed model and exchangeable data; here the model updates after every label and the window slides, so treat the figure as a target and measure it. A set of one is the signal to act alone. The record is a sliding window (400 labels) so it follows drift. Nothing acts alone until 30 labels are in.

## The trust gate

Per kind, count "sure" answers in a row that a person approved without an edit (kind and ticket both right). Any edit resets the count. At 30 the kind could skip review. That is a design: the code counts the streak and nothing skips review. Only "sure" rows count, because those are the rows stage 3 would skip review on. The report estimates how long each kind would take from its "right when sure" rate: the expected wait for 30 successes in a row is `(1 - p^30) / ((1 - p) p^30)` sure answers.

## The benchmark

`bench.py` runs three ways on the same changes, in order. The classic and chain ways learn from the right answer after each change (prequential evaluation: each change is scored before its answer is revealed). This assumes every row is labelled, correctly and at once. The large baseline does not learn and gets no history:

- **classic**: rules and classic models only. Template sentences. No LLM.
- **chain**: the full chain above.
- **large**: one large-model call per change, which also reads the tickets in the same call.

Cost counts every large-model token at the prices in `config/chain.yaml` and every small-model second as electricity (`local_compute`). The benchmark reads a ticket the first time a change needs it, so latency is reported both with that reading and without it (the case where tickets are read as they arrive).

## Simulation

`mode: sim` swaps every language model for `SimLLM`, which reads the answer key and makes mistakes at the rates in `config/sim.yaml`: bad JSON, wrong service, wrong kind, invented values, dropped facts, invented numbers, too-long sentences. The large model's per-call accuracy is the same whether it is asked the narrowed question or the whole job, so the simulation does not build in an advantage for the chain. Timing comes from a token-rate profile per tier. Everything that is not a language model runs for real.

Server-side model fallbacks are left off, so every number measures exactly one model.
