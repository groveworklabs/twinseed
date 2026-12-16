# Contributing & DevOps Conventions

Welcome to `Twinseed`! This document establishes the repository workflow, branch naming, commit conventions, and branch protection standards used to take `Twinseed` cleanly to `v1.0.0` and beyond.

---

## 1. Branch Protection (`main`)

Where GitHub offers rulesets to this repository, the `main` branch is protected by an active GitHub Repository Ruleset (**Protect main**) and these settings; `SECURITY.md` lists any protection GitHub does not offer it:

- **Pull Requests required:** Direct pushes to `main` are blocked; every change lands via a PR.
- **Linear history enforced:** Merge commits are disabled; **Squash & Merge** is the default (using the PR title as the commit subject), with Rebase & Merge available when multi-commit history is intentional.
- **Force pushes & deletions blocked:** `main` cannot be force-pushed or deleted.
- **Required status checks:** `PR Conventions`, `Secret scan`, `Lint`, `Test (Python 3.12)`, `Test (Python 3.15)`, `Build`, `Audit`, `Qualify`, `Scripted suite` and `Governance cases`. CodeQL runs on every pull request, on `main` and weekly, and reports to the Security tab. It is not a required check, so an outage of the service cannot block a merge.
- **Conversation resolution:** All PR review threads must be resolved prior to merge.
- **Auto-delete head branches:** Merged PR branches are deleted automatically on GitHub.

---

## 2. Branch Naming Convention

All feature and maintenance branches must follow:

```text
<type>/<issue-number>-<short-kebab-summary>
```

For small maintenance or documentation changes that have no sub-issue, and only for those, `<issue-number>-` is omitted:

```text
<type>/<short-kebab-summary>
```

A pull request from such a branch closes no issue.

### Allowed Prefixes (`<type>`)

| Prefix | Purpose |
| :--- | :--- |
| `feat/` | New user-facing feature or capability |
| `fix/` | Bug fix |
| `docs/` | Documentation-only changes |
| `chore/` | Tooling, dependencies, repo hygiene |
| `refactor/` | Code restructuring without behavior change |
| `test/` | Adding or improving tests / fixtures |
| `ci/` | GitHub Actions and automation workflows |
| `perf/` | Performance and throughput improvements |
| `security/` | Security fixes and hardening |
| `release/` | Release preparation branches |

> Automated dependency bots (`dependabot/*`, `renovate/*`) are automatically exempted by CI.

**Examples:**

- `chore/2-scaffold-repository-and-ci`: the scaffold sub-issue, "Scaffold the repository, dev environment and CI"
- `feat/5-grade-a-candidate-patch`: the sub-issue "Grade a candidate patch in a fresh container"
- `feat/10-record-attempts-in-a-crash-safe-ledger`: the sub-issue "Record attempts in a crash-safe ledger"
- `fix/49-keep-tokens-of-timed-out-attempts`: a bug fix with its own sub-issue
- `docs/clarify-task-qualification-guide`: a documentation change with no sub-issue; its pull request closes no issue
- `release/15-release-v0.1.0`: the release sub-issue "Release v0.1.0 with the scripted demo"

---

## 3. Commit Messages & PR Titles (Conventional Commits)

PR titles and squash commit messages must follow [Conventional Commits](https://www.conventionalcommits.org/):

```text
<type>(<optional-scope>): <concise imperative summary>
```

Allowed types: `feat`, `fix`, `docs`, `chore`, `refactor`, `test`, `ci`, `perf`, `security`, `build`, `revert`.
Use `!` before `:` (e.g., `feat(api)!: ...`) for breaking changes.

> **Enforced automatically:** The `PR Conventions` GitHub Actions workflow validates both the branch name and PR title on every pull request.

**Examples:**

- `feat(grader): grade a candidate patch in a fresh container`
- `fix(tracking): keep the tokens of attempts that hit the time cap`
- `docs(tasks): explain how to write and qualify a new task`
- `ci: run the scripted suite and the governance cases on every pull request`
- `feat(runner)!: require a pinned output-token budget in every manifest`

---

## 4. Issue & Milestone Workflow

All pre-GA work is tracked under the single **`v1.0.0`** GitHub Milestone:

- **`[v0.N.0]` Parent Issues (`epic`):** Track each vertical release phase and its exit criteria.
- **Sub-Issues:** Linked natively under their parent phase issue.
- **Linking PRs:** The pull request that completes a sub-issue uses `Closes #<number>` in its description, so merging it closes the sub-issue and updates its parent's progress; when a sub-issue needs a second pull request, the earlier one uses `Refs #<number>`.

Each sub-issue is sized for one or two focused pull requests. Each sub-issue owns one branch, named `<type>/<issue-number>-<short-kebab-summary>`. No branch carries work for two issues. Each pull request addresses exactly one sub-issue. The pull request that completes it uses `Closes #<number>`; when a sub-issue needs a second pull request, the earlier one uses `Refs #<number>`.

---

## 5. Pull Request Checklist

Before requesting review or merging a PR, verify:

1. Branch name and PR title pass the `PR Conventions` check.
2. PR links its one sub-issue with `Closes #N`, or `Refs #N` if a later PR will complete it.
3. Tests cover both happy paths and failure/edge cases, and pass.

4. **Twinseed invariants** (when the change touches code, tasks or workflows):
   - A manifest whose variants differ in more than the declared field, model budgets included, is still refused (`AGENTS.md` invariant 1).
   - A live attempt whose record does not report what ran, or reports another variant's revision, failed-check setting or model, is still rejected (invariant 2).
   - Every task touched still holds a qualification record for its current digests and grader image, and the cheating candidates still fail (invariant 3).
   - No evaluator-only check, correct patch or cheating candidate can reach a workspace or the agent's tools (invariant 4).
   - The grader still runs the checks from their own directory, with their own configuration and with plugin autoloading off (invariant 5).
   - A pass still needs every required case run and passed, agreeing with the exit status, and a grader fault re-grades the stored patch rather than rerunning the agent (invariant 6).
   - Committed effects are still counted only from the writer's preview listing, and the duplicating double still fails its case (invariant 7).
   - Ledger events are still appended, never edited, with the started event before the driver and the finished event after the bundle and report are on disk (invariant 8).
   - Timeouts still count as failures with their tokens, missing tokens are still unavailable rather than zero, and infrastructure retries still keep both records (invariant 9).
   - The report still rebuilds from the export alone and agrees with the ledger tally, and no fix edits either side by hand (invariant 10).
   - A held-out study still refuses to start without the protocol's digest and pushed commit, and the verdict still comes only from the protocol's rule (invariant 11).

---

## 6. Versioning & Releases

`Twinseed` follows [Semantic Versioning 2.0.0](https://semver.org/):

- `v0.1.0` – `v0.N.0`: Vertical pre-GA phases leading to feature completion, as planned in `docs/ROADMAP.md`.
- `v1.0.0-rc.1`: Feature-complete release candidate for final testing and sign-off.
- `v1.0.0`: General Availability release with the backwards-compatibility guarantees below.

From `v1.0.0`, within each major version:

- **Command line:** the documented `twinseed` subcommands and options keep their names and meaning.
- **Experiment files:** a manifest, protocol or task file that is valid for one `v1.x` release stays valid, with the same meaning, for every later `v1.x` release.
- **Archives:** a ledger and export published by any `v1.x` release rebuild into the same report with every later `v1.x` release, and the export's columns keep their names and meaning.
- **MLflow layout:** the mapping of study, comparison and attempt onto experiments, parent runs and child runs, and the names of the tags and metrics Twinseed logs, stay the same.
- **Outcomes:** pass rate, tokens per attempt and the adoption rule keep their definitions.

The shared messages follow `parcel-desk`'s version markers, not Twinseed's version. A change that breaks any of the surfaces above waits for the next major version and is marked with `!` in its pull request title.

---

## 7. Development Commands

Twinseed is one uv project. CI runs the same Makefile targets, so a change that passes them locally passes the same checks in CI.

| Command | What it runs |
| :--- | :--- |
| `make setup` | `uv sync --locked`, which prepares `.venv` from `uv.lock` |
| `make lint` | `uv lock --check`, `ruff format --check`, `ruff check` and `mypy` in strict mode |
| `make format` | `ruff format` and `ruff check --fix` |
| `make test` | `twinseed parcel-desk`, then `parcel-desk`'s schema test on the pinned copy, then Twinseed's tests in strict mode; needs Docker running |
| `make build` | `uv build`, which builds the sdist and the wheel |
| `make audit` | `pip-audit` on every locked dependency |
| `make qualify` | `twinseed qualify`: every task under `tasks/` through the grader; reuses a passing record for the same task files, pinned commit and grader image |
| `make governance-cases` | the six governance cases on local doubles: all pass on the faithful double, and the duplicating double fails its lost-response case although the receipt check passes; `make test` runs them too |
| `make scripted-suite` | the scripted study's twelve canned attempts through the whole evaluator, which must give exactly 3/6 for A and 4/6 for B in the ledger, MLflow and the report; `make test` runs it too |

- CI runs `make test` on Python 3.12 and on 3.15, the newest Python for which every locked dependency publishes wheels.
- `uv run twinseed cases [--double duplicating]` runs the six governance cases against a local double, prints each verdict and logs the run to MLflow. Its results go to `.twinseed/cases/<double>/`. It exits 1 when a case fails, as the lost-response case does on the duplicating double.
- `uv run twinseed run studies/scripted/manifest.toml` runs the scripted study, or resumes it, and prints each pair's outcome. Its ledger, attempt records, patch bundles and grader reports go to `.twinseed/studies/scripted/`, which Git ignores. Only one run of a study goes at a time: a second stops with an error and writes nothing.
- `uv run twinseed log .twinseed/studies/scripted` logs that study's ledger to MLflow: a SQLite file and an artifact directory in `.twinseed/mlflow/`. It can run again at any time. It adds no duplicate runs, and it completes a run a crash left unfinished.
- `uv run twinseed report .twinseed/studies/scripted` exports the logged study from MLflow and writes its report. It writes `export.jsonl`, each attempt's artifacts and `report.html` to the study's `export/` directory. The report is checked against an independent tally from the ledger, and is not written if they disagree. With `--protocol studies/scripted/protocol.toml` it also applies that protocol's adoption rule, writes the verdict to the comparison's parent run in MLflow and shows it in the report.
- `uv run twinseed archive .twinseed/studies/scripted --protocol studies/scripted/protocol.toml` writes the study's archive, `scripted-archive.tar.gz`, beside its ledger. It holds the sanitised ledger, the export and the protocol. Each attempt record keeps only the fields its pinned schema defines, and the home directory is written as `~`. The archive is refused if it would publish a credential, a reasoning field or a home-directory path, or if the export disagrees with the ledger.
- `uv run twinseed rebuild scripted-archive.tar.gz` rebuilds the report from an archive's export alone, with no model, network or tracking server, and fails unless it agrees with the tally from the archive's ledger. The manually started `Release check` workflow downloads a release's archives and runs this with the network off.
- `twinseed parcel-desk` clones the pinned tag into `.parcel-desk` (or `TWINSEED_PARCEL_DESK_CLONE`) if it is missing, and fails unless the clone is a clean checkout of the pinned commit. The tag and commit are recorded together in `src/twinseed/parcel_desk.py`.
- A task lives in `tasks/<id>/`, laid out as `src/twinseed/tasks.py` describes. After changing a task, run `uv run twinseed manifest` to rewrite `tasks/manifest.json`, then `make qualify`.
- `uv.lock` changes only through uv. After editing `pyproject.toml`, run `uv lock`; `make lint` fails while the two disagree.
- Settings come from the environment. `.env.example` lists them with no secret values; copy it to `.env`, which Git ignores.
