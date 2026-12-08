# CLAUDE.md

**Read [docs/INDEX.md](docs/INDEX.md) first.** It is the project wiki's front page: what this project is, what lives where and what
to read for each kind of task.

When you change how a chain behaves, update its wiki page in the same change: [catalog chain](docs/catalog-chain.md),
[change-log chain](docs/changelog-chain.md).

Rules that apply everywhere:

- Two separate chains live here: the catalog chain (repository root) and the change-log chain (`changelog-chain/`). They share
  an idea, not code. Do not mix their imports, tests or results.
- Claim only what was measured, and say when labels, sample size or missing data limit it.
- No machine names, network addresses, local paths or personal notes in files or commits.
- Never write results back into the catalog the chain reads.
- Run both test suites before committing (commands in [docs/INDEX.md](docs/INDEX.md#checks)).
