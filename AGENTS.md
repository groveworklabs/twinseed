# Twinseed — Agent Guide

This file is the canonical guide for every coding agent working on Twinseed. Other agent files point here. Read these before a structural change:

- Product specification, guarantees and data model: `docs/PRODUCT.md`
- Roadmap and issue map: `docs/ROADMAP.md`
- Stack decision: `docs/adr/0001-synchronous-python-docker-grader-jsonl-ledger-mlflow-duckdb.md`
- Branch, commit and pull request conventions: `CONTRIBUTING.md`
- Security invariants and reporting: `SECURITY.md`

## 1. Architecture and Hard Boundaries

Twinseed is one synchronous Python package with a command line. It drives the agent and the grader as separate processes and Docker containers, and keeps its own append-only ledger as the record of truth. In data-flow order:

- **The workspace builder** exports `app/` from Twinseed's own clone of the pinned `parcel-desk` tag and applies the task's start patch.
- **The drivers** run the attempts:
  - the scripted driver emits canned attempts;
  - the Latticevine adapter starts Latticevine's workflow at a pinned revision on a local model;
  - recorded runs re-grade archived attempts.
- **The grader** turns each candidate patch into a verdict in a fresh container.
- **The governance case runner** reads the writer's preview listing and Briarhedge's governance case.
- **The ledger** stores every event.
- **MLflow** is logged from the ledger, into a local SQLite file.
- **Twinseed's export** is built from MLflow.
- **DuckDB** analyses the export.
- **Jinja2** renders the static report.

Boundaries:

- **The ledger and MLflow.**
  - Only the ledger writer appends to the ledger.
  - MLflow, the export, the analysis and the report are derived from the ledger, and nothing is ever written back into it.
- **The pinned clone.** Only the workspace builder, the grader and the message reader read Twinseed's clone of `parcel-desk`; the reader reads only the message schemas. It is never mounted in, copied into or placed beside an agent's workspace.
- **Evaluator-only files.** Only the grader and qualification read the evaluator-only checks, the reference patches, the second correct patches and the cheating candidates. Drivers and the Latticevine adapter never import or open them.
- **The live model.** Twinseed reaches the model only through Latticevine's adapter. Twinseed itself never calls a model.
- **Shared messages.**
  - The attempt record, the preview listing and the governance case are validated with `jsonschema` against the schemas of the pinned `parcel-desk` tag.
  - Never define, copy or generate their fields here. A change of shape is a `parcel-desk` change.
- **Containers.** Workspace and grader containers run with no network. Every container is removed when its attempt or grading ends, on every path.
- **Workspaces.** Never run Git on a workspace's own `.git`: the agent can rewrite its config, hooks and filters to run code on the host. Read the candidate patch through the attempt's private `base.git`, as `twinseed.workspace` does.
- **Ruled out by ADR-0001.** Do not add any of these without a new ADR:
  - an async runtime, threads for attempts, or parallel attempts in a live study;
  - NumPy, pandas or SciPy as direct dependencies;
  - a tracking server, a database server or a web framework;
  - an LLM judge;
  - `mlflow.genai.evaluate` as a runner, or `compare_evaluations` as a verdict;
  - mlflow-export-import;
  - the Docker SDK;
  - a paid or hosted model, or hosted sandboxes;
  - live attempts on GitHub-hosted or self-hosted runners;
  - models generated from `parcel-desk` schemas;
  - an agent loop of Twinseed's own;
  - a replay server for model responses.

## 2. Non-Negotiable Invariants

Each invariant keeps one of the six guarantees in `docs/PRODUCT.md`, named in brackets.

1. **One declared difference** (guarantee 1). The manifest validator refuses any comparison whose resolved A and B configurations differ in more than the one declared field. That includes the context window, the maximum output tokens, the sampling settings and both caps. Never bypass it, and never let a driver read a setting that is not in the manifest. Prevents a comparison that changes two things at once.
2. **Check what ran** (guarantee 1). Score a live attempt only when its attempt record reports the Latticevine revision, the failed-check setting and the model it ran, and they match its variant. Otherwise reject it. Prevents scoring an attempt from the wrong variant.
3. **Only qualified tasks are scored** (guarantee 2).
   - Before any attempt on a task is scored, the task must hold a qualification record for its current file digests, pinned commit and grader image digest.
   - That record shows the base failing its intended check with a test failure, both correct patches passing every check, and the test-deleting and `conftest`-injecting candidates both failing.
   - Changing a task, the grader image or the pinned base reruns qualification.

   Prevents scoring against a broken or overspecified test.
4. **Evaluator-only files never reach the agent** (guarantee 3). Evaluator-only checks, correct patches and cheating candidates are never copied into a workspace, mounted in an agent's container, or left on a path the agent's tools can read. Prevents an agent passing by reading the answers.
5. **The grader trusts nothing the candidate wrote** (guarantee 3).
   - Grade in a fresh container from the clean base.
   - Copy the checks in after the patch, into their own directory.
   - Run them with their own configuration (`-c`, `--rootdir` and `--confcutdir`) and with plugin autoloading off.

   Prevents a `conftest.py` or plugin in the patch from rewriting outcomes.
6. **A pass needs evidence** (guarantee 3).
   - Every required case ID must be present, have run and have passed, and agree with the exit status.
   - A missing report, an empty parse, an error or a skip is a fail.
   - A grader fault is a grader failure. It re-grades the stored patch once and never runs the agent again.

   Prevents a suite that never ran from counting as a pass.
7. **Count effects from the writer** (guarantee 4).
   - Committed previews come only from the writer's preview listing, joined to tool events by operation ID, never from the agent's response.
   - The case runner checks that required evidence precedes approval, that every preview matches its approved patch, and that a retried operation produces one committed result.
   - A duplicate or an unapproved effect fails the case, whatever the patch score. The double that writes a duplicate stays in CI.

   Prevents trusting the agent's own account.
8. **The ledger is append-only and written first** (guarantee 5).
   - Write a started event before the driver runs.
   - Write a finished event only after its patch bundle and grader report are on disk, and sync after each event.
   - Never edit or delete a ledger line.
   - On resume, a started event with no finished event is an infrastructure failure, and a half-written last line is discarded.

   Prevents an attempt being lost or rewritten by a crash.
9. **Every attempt counts** (guarantee 5).
   - Timeouts and exhausted budgets are failures, and their tokens count.
   - A missing token count is unavailable, never zero.
   - An infrastructure failure is retried once, with both records kept and the retry naming the attempt it supersedes. That includes an attempt that started and never finished, and one Twinseed killed at the cap plus one minute.
   - Only the designated attempt for each slot is scored.

   Prevents a variant looking cheaper because its expensive attempts vanished.
10. **Rebuild and reconcile, never patch over** (guarantee 5).
    - The report is built from the export alone, with no model, network or tracking server.
    - The independent tally from the ledger must agree with it on every scored attempt.
    - MLflow logging can be rerun and is keyed on Twinseed's run ID.
    - Never resolve a disagreement by editing the export, the ledger or the report by hand.

    Prevents publishing a number nobody can reproduce.
11. **Frozen means committed and pushed** (guarantee 6).
    - A held-out study starts only when its first ledger event carries the digest and the pushed commit of its protocol. The protocol is not edited after that.
    - The verdict comes only from the protocol's rule.
    - No task is dropped after results are seen, and there is no interim look.

    Prevents choosing the analysis after seeing the data.

## 3. Stack Discipline

- **Generated files.** Twinseed generates no code: shared messages are validated against the pinned schemas, never turned into models. `uv.lock` is written only by uv, never by hand.
- **Migrations.** Twinseed has no database of its own and no migrations. MLflow manages its SQLite schema itself; never edit it.
- **The ledger's event format is versioned.** A change that published archives could not be read with needs a new version and a reader for the old one.
- **Pinned inputs change only in a pull request of their own,** which reruns qualification:
  - the `parcel-desk` tag and commit, recorded together in `src/twinseed/parcel_desk.py`;
  - the Latticevine revision;
  - the model file's SHA-256;
  - the grader image digests, and the digests of its base images in `src/twinseed/grader.py`.
- **Runtime hygiene.**
  - Every subprocess and container has a timeout, and every container is started with `--rm` and with recorded CPU and memory limits.
  - Code is synchronous: no `asyncio` and no threads for attempts.
  - Times are stored in UTC.
  - Randomness uses a recorded seed, and bootstrap indices are drawn only through `random.random()`.
  - Errors from the agent, the grader and the infrastructure are recorded as three different outcomes, never merged.
- **Verification before pushing.** CI runs the same Makefile targets, so run them first:
  - `make setup` prepares the environment with `uv sync --locked`.
  - `make lint` runs `uv lock --check`, `ruff format --check`, `ruff check` and `mypy` in strict mode. `make format` fixes what Ruff can.
  - `make test` fetches and verifies Twinseed's clone of the pinned `parcel-desk` (`twinseed parcel-desk`), runs `parcel-desk`'s schema test on that copy, then runs Twinseed's tests in strict mode. It needs Docker running, and network access the first time. CI runs it on Python 3.12 and 3.15, the newest Python for which every locked dependency publishes wheels.
  - `make build` builds the wheel, and `make audit` runs `pip-audit` on the locked dependencies.
  - `make qualify` qualifies every task under `tasks/` through the grader on this machine's architecture, and CI's `Qualify` job runs it on amd64. A task's layout is described in `src/twinseed/tasks.py`. After changing any task file, run `uv run twinseed manifest`: `make test` fails while `tasks/manifest.json` disagrees with the tasks.
  - `make scripted-suite` runs the scripted study's twelve canned attempts, which must give exactly 3/6 for A and 4/6 for B in the ledger, MLflow and the report, and CI's `Scripted suite` job runs it. `make governance-cases` runs the six governance cases on local doubles, and CI's `Governance cases` job runs it: all six pass on the faithful double, and the duplicating double fails its lost-response case although the receipt check passes.

## 4. Git, Branch and Pull Request Workflow

- Never push to `main`. Every change lands through a pull request, as the `Protect main` ruleset enforces.
- All work toward `v1.0.0` sits in one milestone, with one epic per phase and the sub-issues under their epics.
- Each sub-issue owns one branch, named `<type>/<issue-number>-<short-kebab-summary>`. No branch carries work for two issues.
- Each pull request addresses exactly one sub-issue. The pull request that completes it uses `Closes #<number>`; when a sub-issue needs a second pull request, the earlier one uses `Refs #<number>`.
- A branch without an issue number is only for a small maintenance or documentation change that has no sub-issue, and its pull request closes no issue.
- Branch names are lowercase and use a prefix from `CONTRIBUTING.md`. Pull request titles follow Conventional Commits with a type from `CONTRIBUTING.md`. The `PR Conventions` check enforces both.
- Never commit secrets, a real environment file, a model file or an unsanitised ledger. The secret scan and push protection catch mistakes; they do not replace care.
