Follow `AGENTS.md` at the repository root. It is the canonical guide for every coding agent in this repository.

## Quick reference

- Product specification: `docs/PRODUCT.md`. Roadmap: `docs/ROADMAP.md`. Stack decision: `docs/adr/0001-synchronous-python-docker-grader-jsonl-ledger-mlflow-duckdb.md`.
- The stack: synchronous Python, a Docker grader, an append-only JSON Lines ledger as the record of truth, MLflow on local SQLite logged from the ledger, DuckDB and a static Jinja2 report. There is no async runtime, server, LLM judge or NumPy/pandas dependency. Shared message fields are never defined here; they are validated against the pinned `parcel-desk` schemas.
- The invariants, in full in `AGENTS.md`:
  1. one declared difference;
  2. check what ran;
  3. only qualified tasks are scored;
  4. evaluator-only files never reach the agent;
  5. the grader trusts nothing the candidate wrote;
  6. a pass needs evidence;
  7. count effects from the writer;
  8. the ledger is append-only and written first;
  9. every attempt counts;
  10. rebuild and reconcile, never patch over;
  11. frozen means committed and pushed.
- Branches: `<type>/<issue-number>-<short-kebab-summary>`. Pull request titles: Conventional Commits.
- Each pull request addresses one sub-issue: `Closes #<number>` from the one that completes it, `Refs #<number>` from an earlier one.
- Verification commands: `make lint` and `make test` (Docker running). CI also runs `make build` and `make audit`. CI also runs `make qualify` and `make scripted-suite`. `make governance-cases` arrives with its sub-issue.
