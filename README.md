# Twinseed

A paired evaluation lab for coding-agent harness changes.

> **Status:** `v0.2.0`, a scripted comparison with its statistics and verdict. Twinseed qualifies its six development tasks and runs a scripted study through the whole evaluator into the ledger, MLflow and an HTML report. The report gives pass rate and tokens per attempt with task-level intervals and sign-flip tests, a denominator audit, and a protocol's verdict. The study's archive rebuilds the report offline. The six governance cases run on local doubles. Live attempts on Latticevine and the held-out study come in later releases ([roadmap](docs/ROADMAP.md)).

## Why Twinseed?

A team edits its agent's instructions, adds a tool and upgrades the model in one afternoon, and the next five tasks feel faster. It cannot tell which change helped, whether easier tasks drove the improvement, or which cases that used to work now fail.

Twinseed compares two versions of a coding-agent harness that differ in one declared behaviour, on the same maintenance tasks, with the model and budgets held fixed. It grades every patch independently, against checks the agent never saw. It reports pass rate and cost side by side, with task-level uncertainty, so that a regression is as easy to see as a win.

Twinseed is the evaluation part of the Grovework Labs flagship trio. It drives Latticevine's agent workflow, and it checks Briarhedge's approval gateway with six governance cases that count committed effects from the writer's own records, never from what the agent says.

## Quickstart: the scripted demo

You need Git, [uv](https://docs.astral.sh/uv/) 0.13.7 or later, and Docker running. No model and no API key are needed.

```bash
git clone --branch v0.2.0 https://github.com/groveworklabs/twinseed.git
cd twinseed
uv sync --locked
uv run twinseed parcel-desk
uv run twinseed run studies/scripted/manifest.toml
uv run twinseed log .twinseed/studies/scripted
uv run twinseed report .twinseed/studies/scripted --protocol studies/scripted/protocol.toml
uv run twinseed archive .twinseed/studies/scripted --protocol studies/scripted/protocol.toml
uv run twinseed rebuild .twinseed/studies/scripted/scripted-archive.tar.gz --out .twinseed/rebuilt
```

`twinseed parcel-desk` clones the pinned Parcel Desk application. `twinseed run` then:
1. builds the grader image;
2. qualifies the six development tasks;
3. runs twelve scripted attempts, A and B on each task.

It prints each pair and ends with `A passed 3 of 6.` and `B passed 4 of 6.`. The first run takes a minute or two, mostly to build the image.

`twinseed log` writes the study to a local MLflow store. `twinseed report` then:
1. exports the study from the store;
2. checks every attempt against an independent tally from the ledger;
3. applies the scripted protocol's adoption rule;
4. writes `.twinseed/studies/scripted/export/report.html`, which opens with the network off.

The report sets pass rate and tokens per attempt side by side, each with a studentized bootstrap interval and an exact sign-flip test. Its denominator audit accounts for every scheduled slot. Its verdict is `inconclusive`, because one timed-out attempt reported no token counts, and a missing count never counts as zero.

`twinseed archive` writes the study's sanitised ledger, its export and its protocol as one archive. `twinseed rebuild` rebuilds the same report and verdict from that archive alone, with no model, network or tracking server, and fails if the export and the ledger disagree.

`uv run twinseed cases` runs the six governance cases against a faithful local double, and all six pass. `uv run twinseed cases --double duplicating` runs them against a double that commits a retried preview twice: its lost-response case fails, although its receipt check passes.

The scripted manifest pins the grader image by its ID:
- arm64, built by Docker Desktop 29.10;
- amd64, built on GitHub's Ubuntu runners.

If your Docker builds the image to another ID, `twinseed run` stops and names both IDs, as it does for any pinned input that differs.

## Architecture

```mermaid
flowchart LR
    Tasks["Task pack +<br>pinned parcel-desk tag"] --> Runner["Paired schedule<br>+ fresh workspaces"]
    Runner --> Driver{"Driver"}
    Driver -- scripted --> Rec["Attempt record + patch"]
    Driver -- live --> LV["Latticevine workflow<br>on a local model"]
    LV --> Rec
    Rec --> Grader["Grader in a fresh container"]
    Grader --> Ledger[("Ledger")]
    Ledger --> MLflow[("MLflow")]
    MLflow --> Export["Export"]
    Export --> Report["DuckDB analysis<br>+ static report"]
    Ledger -. "independent tally must agree" .-> Report
```

Each attempt runs in a fresh workspace built from a pinned copy of the Parcel Desk sample application, either through a scripted driver or through Latticevine's workflow on a local model. The grader applies the candidate patch to a clean base in its own container and runs the evaluator-only checks. Every event goes to an append-only ledger, from which MLflow, the export and the report are built. The components and the data model are in [docs/PRODUCT.md](docs/PRODUCT.md).

## Core Capabilities (`v1.0.0` Scope)

When `v1.0.0` ships, Twinseed will:

- **Qualify tasks** before scoring them. Each task's base must fail its intended check, two differently written correct patches must pass, and patches that delete a test or inject test configuration must fail.
- **Refuse a comparison that changes two things.** Variants A and B may differ only in the one field the experiment manifest declares.
- **Run paired, order-balanced attempts.** The scripted driver tests the evaluator. Latticevine's workflow, on a pinned local model, measures a live agent.
- **Grade independently** in a fresh container. A pass needs every required check to have run and passed.
- **Run six governance cases** against local doubles in CI and against the real Latticevine and Briarhedge adapters. A duplicate preview fails a case even when every receipt check passes.
- **Account for every attempt** in a crash-safe ledger, with timeouts counted as failures and infrastructure retries kept.
- **Report pass rate and tokens per attempt side by side,** each with a task-level bootstrap interval and an exact sign-flip test. The recommendation follows a protocol frozen before the held-out study, and "inconclusive" is a valid answer.
- **Rebuild the report offline** from the published archive, with no model and no network.
- **Publish a held-out study** of how two ways of reporting a failed check to the agent affect cost and task completion: 12 tasks and 240 attempts.

## Tech Stack

- **Language and tooling:** Python 3.12 or later, managed with uv.
- **Data models:** Pydantic.
- **Shared messages:** validated with `jsonschema` against the pinned `parcel-desk` schemas.
- **Isolation:** Docker and Git, driven through their command lines.
- **Grading:** pytest, reading JUnit XML reports.
- **Records:** an append-only JSON Lines ledger.
- **Tracking:** MLflow on a local SQLite file.
- **Analysis:** DuckDB, with the statistics in standard-library Python.
- **Report:** Jinja2.
- **CI:** GitHub Actions.
- **The live study:** Qwen3-Coder-30B-A3B-Instruct, served by llama.cpp on one Apple Silicon Mac.

The reasons are in [ADR-0001](docs/adr/0001-synchronous-python-docker-grader-jsonl-ledger-mlflow-duckdb.md).

## Documentation

- [Product specification](docs/PRODUCT.md)
- [Roadmap to `v1.0.0`](docs/ROADMAP.md)
- [Stack decision (ADR-0001)](docs/adr/0001-synchronous-python-docker-grader-jsonl-ledger-mlflow-duckdb.md)
- [Agent guide](AGENTS.md)
- [Contributing](CONTRIBUTING.md) and [security policy](SECURITY.md)

## License

MIT. See [LICENSE](LICENSE).
