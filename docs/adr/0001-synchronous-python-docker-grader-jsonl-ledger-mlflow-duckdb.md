# ADR-0001: A synchronous Python evaluator with a Docker grader, a JSON Lines ledger, MLflow on SQLite and DuckDB

- **Status:** Proposed
- **Date:** 2026-12-15
- **Decision makers:** `edward-sf` (owner)

## Context

Twinseed compares two versions of a coding-agent harness that differ in one declared behaviour, on the same maintenance tasks against `parcel-desk`'s application. It grades every patch independently, and reports pass rate and tokens per attempt side by side with task-level uncertainty. `docs/PRODUCT.md` states its six guarantees.

### What the brief proposed

| Layer | The brief's choice | Its reason, in the brief's words |
| :--- | :--- | :--- |
| Orchestration | Python, asyncio and Pydantic | "Makes budgets, trial records and adapter contracts explicit" |
| Execution | Local containers, Git and pytest | "Rebuilds the same starting point for each trusted fixture" |
| Agent adapter | Scripted driver, an adapter that drives Latticevine's workflow and a local model command | "Separates evaluator testing from measured live behavior" |
| Experiment tracking | MLflow Tracking with a local SQLite backend and artifact directory | "Groups related runs and exposes scores, configurations and artifacts for inspection" |
| Dataset versioning | MLflow dataset inputs plus a hashed task manifest in Git | "Identifies the exact task split, fixture, evaluator and reference revisions" |
| Analysis | DuckDB and NumPy | "Supports inspectable joins and task-level bootstrap estimates" |
| Reporting | Jinja2 and embedded charts with HTML tables | "Creates a portable report with links to raw evidence" |

The brief also asks for:

- "one experiment per study, one parent run per comparison and a child run per physical attempt";
- "one downloadable experiment export with stable IDs";
- a JSON Lines event log, compressed patch bundles and a static HTML report;
- CI that runs "the scripted scoring suite and six governance smoke cases on every change".

### Constraints

**Fixed by the owner:**

- **The showcased stack:** Python, MLflow for experiment tracking, DuckDB for analysis, pytest for grading and GitHub Actions for CI.
- **The live study drives Latticevine's workflow at one pinned revision through an adapter.**
  - The two variants differ only in how that workflow reports a failed check to the agent: the start of the log for A, the failing assertion and nearby frames for B. Both get the same 4 KiB limit, full-log handle and read tool.
  - Twinseed keeps a scripted driver for its own checks.
  - Latticevine owns the trio's one agent loop and builds the failed-check setting and the local model adapter. Twinseed pins and records them.
- **The evaluation design:**
  - a pilot on six development tasks fixes the repetition count and the margins;
  - the plan is ten repetitions per variant on twelve held-out tasks: 240 attempts and up to 40 hours of serial agent time;
  - pass rate and tokens per attempt are reported side by side, each with a task-level bootstrap interval and an exact sign-flip test;
  - the adoption rule is the brief's release-gate rule. An inconclusive result is valid.
- **Tasks are patches against a pinned tag of `parcel-desk`'s application,** and the task files stay in Twinseed. An agent's checkout is an export of `app/` with no git history. Check reports are JUnit XML in pytest's `xunit2` family, as `parcel-desk` settled.
- **Committed results are counted from the writer's preview listing,** never from the agent's response. One double writes a duplicate on purpose.
- **The six governance cases run on local doubles in the first version,** and against the real adapters before any schema in the trio is frozen. Twinseed is released last in the trio.
- **The shared messages live in `parcel-desk`.** Twinseed decides the shapes of the attempt record, the preview listing and the governance case, and they are recorded there. This repository refers to them by name.
- **Everything else in the brief and in the build guide's contract table, as written.** That includes:
  - per-attempt caps of 20 tool calls and ten minutes;
  - one retry for an infrastructure failure;
  - timeouts counted as failures;
  - runs tagged scripted, recorded or live;
  - no paid model;
  - the model details published.
- **Open source under MIT,** with the owner as the only reviewer.
- **The live study runs on the owner's Mac,** an Apple M5 Pro with 48 GB of unified memory, and not on a GitHub-hosted runner (assumptions A1 and A4, confirmed in the playback).

**Open, settled here:**

- the local model and inference runtime;
- how attempts map onto MLflow runs;
- whether each task gets a second, differently written correct patch;
- the remaining libraries: the brief's asyncio, Pydantic, local containers, NumPy and Jinja2 are proposals, not fixed.

Week estimates are settled in the roadmap.

### Peers reviewed

Each peer runs coding agents on tasks and grades their output independently. None was chosen for its stack, and none uses MLflow or DuckDB.

| Peer | Link | Stack | What it tells us |
| :--- | :--- | :--- | :--- |
| SWE-bench harness | [run_evaluation.py](https://github.com/SWE-bench/SWE-bench/blob/main/swebench/harness/run_evaluation.py) | Python, Docker image layers, plain log files | The test patch is applied only at grading time. [grading.py](https://github.com/SWE-bench/SWE-bench/blob/main/swebench/harness/grading.py) cross-checks the exit code against the parsed log, treats an empty parse as invalid and counts a skipped required test as a failure. OpenAI found 61.1% of samples flagged for tests that may reject valid solutions. |
| Terminal-Bench 2.x on Harbor | [verifier.mdx](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/tasks/verifier.mdx) | Python ≥3.12, Pydantic, Jinja2, Docker or hosted sandboxes, JSON trial results | Verification runs in a fresh environment. CI requires the reference to score 1.0 and a do-nothing agent 0.0. [An error policy](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/jobs/error-classification.mdx) maps each error to retry, grade and valid flags. Each trial records tokens and cost. |
| Inspect AI | [handling errors](https://inspect.aisi.org.uk/handling-errors.html) | Python ≥3.11, AnyIO, Pydantic, NumPy, Docker sandboxes, `.eval` logs | Repetitions ("epochs") are reduced per sample. Errors are kept apart from scores, with retries recorded and a warning that they shift the distribution. It offers a clustered standard error, but scorers run in the main process, not in the sandbox. |
| HAL and hal-harness | [HAL](https://hal.cs.princeton.edu/) | Python, Weave, Docker or VMs, JSON run files | Cost beside accuracy. One scaffold and model pair cost 9× another for about 2 points of accuracy. About 40% of failed tasks met environmental barriers, and providers swapped weights ([paper](https://arxiv.org/html/2510.11977)). |
| Aider benchmark | [benchmark README](https://github.com/Aider-AI/aider/tree/main/benchmark) | Python in a Docker container, YAML reports | One harness behaviour (the edit format) is varied with the model fixed. It records pass rates on the first and second try, malformed responses, timeouts, cost and time. Serving settings moved one model from 72.2% to 51.9% ([quantization post](https://aider.chat/2024/11/21/quantization.html)). |
| SWE-agent and mini-swe-agent | [SWE-agent paper](https://arxiv.org/html/2405.15793v3) | Python, Pydantic, SWE-ReX in Docker, JSON trajectories | Interface ablations with the model fixed moved SWE-bench Lite by 3–6 points. Six runs gave 17.94 ± 0.49% resolved, but pass@6 was 32.67%. mini-swe-agent hands its predictions to the SWE-bench harness for grading. |

The decisions the owner left open rest on current documentation rather than on peers:

- **MLflow.** The [3.18.0 release](https://mlflow.org/releases/3.18.0/), [GenAI evaluation](https://mlflow.org/docs/latest/genai/eval-monitor/), [comparing evaluation runs](https://mlflow.org/docs/latest/genai/eval-monitor/comparing-evaluation-runs/), [the tracking API](https://mlflow.org/docs/latest/ml/tracking/tracking-api/) and [mlflow-export-import's governance notes](https://github.com/mlflow/mlflow-export-import/blob/master/README_governance.md).
- **The local model.** [Qwen3-Coder-30B-A3B-Instruct's card](https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct), [the llama.cpp server README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) and [its function-calling notes](https://github.com/ggml-org/llama.cpp/blob/master/docs/function-calling.md).
- **The statistics.** [Miller](https://arxiv.org/html/2411.00640v1), [Bowyer et al.](https://arxiv.org/html/2503.01747), [Cameron, Gelbach and Miller](https://www.nber.org/papers/t0344), [Hemerik and Goeman](https://arxiv.org/html/1912.02633), and a simulation of the owner's design made during the research.

### Problems found in the brief's proposal

1. **The export cannot rely on MLflow's export tool for stable IDs.** mlflow-export-import keeps no run IDs on import: "System attributes by definition cannot be preserved" ([governance notes](https://github.com/mlflow/mlflow-export-import/blob/master/README_governance.md)). Its README was last updated in May 2024.
2. **MLflow 3's GenAI evaluation would distort the study if it drove it.**
   - `mlflow.genai.evaluate` with a prediction function makes N+1 calls, and the extra call would be an unrecorded attempt ([FAQ](https://mlflow.org/docs/latest/genai/eval-monitor/faq/)).
   - `compare_evaluations` is experimental. It excludes rows "whose key appears more than once in a run", so ten repetitions of a task would not pair ([comparing evaluation runs](https://mlflow.org/docs/latest/genai/eval-monitor/comparing-evaluation-runs/)).
   - Evaluation datasets "require an MLflow Tracking Server" ([datasets](https://mlflow.org/docs/latest/genai/datasets/)).

   The brief's parent/child layout is still current. MLflow's own example for repeated trials uses nested runs ([evaluation examples](https://mlflow.org/docs/latest/genai/eval-monitor/running-evaluation/eval-examples/)).
3. **"A local model command" leaves out the settings that matter most.** Aider measured a 20-point swing from quantisation, provider and context window. llama.cpp warns that prompt caching "can cause nondeterministic results" and that its seed defaults to random. The runtime, the model file and every serving setting must be pinned and recorded.
4. **asyncio has nothing to coordinate.** The live study is serial on one local model with one inference slot, and CI runs 12 scripted attempts and six cases. Concurrency would add nondeterminism and gain nothing.
5. **A task-level percentile bootstrap under-covers at 12 tasks.** It covered about 90% in the simulation. Bowyer et al. and Cameron, Gelbach and Miller report the same failure with few units. The studentized variant was within a point of 95%.
6. **The pass-rate comparison can detect only large effects,** and the brief's release gate already asks for the smallest detectable difference to be stated.
   - At 12 tasks × 10 repetitions, the exact sign-flip test has 80% power only for a true gain of about 18–20 points.
   - A truly equal B clears a 16-point non-inferiority margin only 80% of the time.
   - Most harness changes will therefore be inconclusive on pass rate. The token outcome has about 80% power at 0.9 standard deviations of the task-level differences.
7. **The 40-hour budget equals the cap.** 240 attempts at the ten-minute cap is exactly 40 hours, so the plan fits only if attempts average well under the cap. Community throughput figures suggest three to five minutes per attempt for the chosen model. No figure exists for an M5 Pro.
8. **The brief does not say where token counts come from.** Harnesses count tokens differently: the preprint the brief cites compared a total-only field with prompt, completion and cached tokens ([arXiv 2607.22585](https://arxiv.org/html/2607.22585v1)). Logs repeat messages ([arXiv 2609.33812](https://arxiv.org/html/2609.33812)).
9. **"Detect missing checks" needs a concrete rule.** SWE-bench shows that a patch can print its own `PASSED` lines. A pass must be cross-checked against the exit status and the expected case IDs.
10. **NumPy is not needed.** The inference runs on 12 task-level numbers. The exact test enumerates 4,096 sign vectors, and the standard library does both.

No problem was found with:

- Python and Pydantic;
- containers with Git and pytest for a clean starting point, where all six peers use Docker;
- a JSON Lines event log as the primary record, where all six peers keep plain files;
- MLflow with a local SQLite backend, which has been MLflow's default since 3.7.0, while its file store raises an error by default since 3.13.0;
- DuckDB;
- Jinja2.

## Decision

The stack by component.

**Runtime and packaging**

- **Python 3.12 or later, managed with uv and a committed lock file.**
  - Harbor requires 3.12.
  - MLflow's `master` already requires 3.11 ([pyproject](https://github.com/mlflow/mlflow/blob/master/pyproject.toml)).
  - `parcel-desk`'s application targets 3.12, so the agent's checkout and the grader share one interpreter line.
- **One package, `twinseed`, with a command line built on `argparse`.** It is distributed as a wheel attached to each GitHub release.

**Orchestration: synchronous, one process at a time**

- **Plain synchronous Python, using `subprocess` with timeouts, for the scheduler, the drivers and the grader.**
  - Each attempt's ten-minute cap is enforced by Twinseed, which ends the driver's process tree.
  - The 20-tool-call cap is passed to Latticevine and checked again against the attempt record.
- **Pydantic v2 models for Twinseed's own files and records:**
  - the experiment manifest;
  - the frozen protocol;
  - task files;
  - ledger events.

  The manifest validator resolves both variants and refuses a comparison whose configurations differ in anything but the declared field (guarantee 1).
- **`jsonschema` validates the shared messages against the schemas of the pinned `parcel-desk` tag.** This is the conformance route `parcel-desk` gives its consumers. Twinseed generates no models from those schemas, so nothing can drift from them.

**Execution: Docker and Git through their command lines**

- **Workspaces.**
  - For each attempt, Twinseed exports `app/` from its own clone of the pinned `parcel-desk` tag (`git archive <tag>:app`), outside the agent's reach.
  - It applies the task's start patch and commits the result as the base of a new Git repository.
  - The commands that run the agent's code run in a per-attempt container. The container has no network, its own caches, and recorded CPU and memory limits. Twinseed supplies those commands through the task's one-step plan.
- **The grader image.** It is built once per pinned `parcel-desk` tag, with the application's locked dependencies installed, and is identified by its image digest.
- **Docker** is Docker Engine on the Linux CI runners and Docker Desktop on the owner's Mac. Docker Desktop is free for personal and non-commercial open-source use ([licence](https://docs.docker.com/subscription-billing/desktop-license/)). No Docker SDK is used.
- **Why containers.** All six peers isolate in Docker. Aider runs in a container because model-written code is unreviewed. Harbor's fresh verifier environment is the pattern for guarantee 3.

**The agent and the local model**

- **The drivers.**
  - The scripted driver emits canned attempt records and patches.
  - The Latticevine adapter starts Latticevine's workflow at the pinned revision with the variant's failed-check setting, the budgets and the task's one-step plan. It reads back an `attempt_record/v1`.
  - The recorded driver serves model responses captured from a live attempt through a local replay endpoint, so CI can exercise the adapter without a model.
- **The live model: Qwen3-Coder-30B-A3B-Instruct, as the Q8_0 GGUF file from Unsloth (32.5 GB).**
  - It is pinned by the Hugging Face commit and the file's SHA-256.
  - It is served by llama.cpp's `llama-server` as a local OpenAI-compatible endpoint.
- **Why this model:**
  - It is Apache-2.0.
  - It "supports only non-thinking mode", so its output per turn stays small and no reasoning content is lost through LangChain's `ChatOpenAI`.
  - Its 3.3B active parameters keep decoding fast.
  - Its card says it "excels in tool calling".
  - It fits in 48 GB with room for its cache.
  - Its modest independent scores leave headroom, so A should solve some attempts and not all.
- **Why this runtime:**
  - llama.cpp is MIT-licensed.
  - Every response carries `usage` with `prompt_tokens` and `completion_tokens`.
  - It exposes the settings that need pinning.
- **Server settings:** `--jinja`, one slot (`-np 1`), `cache_prompt` off, an explicit context of at least 32,768 tokens, and the model card's sampling settings.
- **Seeds.** Each request gets a seed derived from the task and the repetition. A and B share it within a pair and it differs between repetitions.
- **What each live run records:**
  - the model identifier and quantisation;
  - the runtime version;
  - the context window;
  - the hardware;
  - the decoding settings;
  - the seed rule.
- **Fallbacks,** in this order: Q6_K (25.1 GB) if memory is tight; Ollama, pinned by its model digest, as the runtime; Qwen3.6-35B-A3B with thinking off as the model.
- **What the pilot must confirm before the held-out study:**
  - the server does not fall back to "Chat format: Generic";
  - the model fits in memory;
  - A solves some attempts and not all;
  - the mean attempt time is well under ten minutes.

**Grading**

- **pytest, run with the checks' own configuration (`-c` and `--rootdir`) in a fresh container.**
  - The container starts from the clean base with the candidate patch applied.
  - The evaluator-only checks and the authoritative tests are copied in after the patch.
  - Reports are pytest's `xunit2` XML, parsed with the standard library.
- **When an attempt passes:** every required case ID must appear, have run and have passed, and the result must agree with the exit status. A missing report, an empty parse, an error or a skip in a required case is a fail. A container or harness fault is a grader failure (guarantee 3). These rules follow SWE-bench's grading guards.
- **Qualification runs the same grader** (guarantee 2), on:
  - the base, which must fail its intended check with a test failure;
  - the reference patch and a second, differently written correct patch, which must both pass every check;
  - a candidate that deletes or weakens a public test, which must fail.

  It follows Harbor's reference-and-do-nothing rule, and OpenAI's finding that tests often reject valid solutions.
- **Governance cases** read the writer's `preview_listing/v1` and Briarhedge's `governance_case/v1`, and join them to the attempt by operation ID. More than one preview for an operation, or an effect without an approving decision, fails the case (guarantee 4).

**The ledger: the record of truth**

- **One append-only JSON Lines event log per study,** with gzip-compressed patch bundles and the grader's reports beside it.
- **What every event carries:**
  - Twinseed's run ID for the attempt;
  - the task, variant, repetition and attempt number;
  - the mode (scripted, recorded or live);
  - the stop reason and the verdict;
  - the token counts, elapsed time and tool calls;
  - the patch digest;
  - for a retry, the ID of the attempt it supersedes.
- **Tokens come from the attempt record:** input and output tokens as the endpoint reported them. A missing count is unavailable, never zero. A and B are counted the same way.
- **Why a ledger:** all six peers keep plain files as their record and re-grade from them. The ledger is what the independent rebuild in guarantee 5 reads.

**Experiment tracking: MLflow, logged from the ledger**

- **The package: `mlflow-skinny` 3.18, with `sqlalchemy` and `alembic`,** logging to a local `sqlite:///` file and a local artifact directory.
  - The skinny package's README names these as what SQL-based storage needs ([README](https://github.com/mlflow/mlflow/blob/v3.18.1/libs/skinny/README_SKINNY.md)).
  - The full `mlflow` package, needed only for the UI, is an optional extra. It avoids putting pandas, SciPy, scikit-learn and matplotlib in every installation.
  - If the scaffold sub-issue finds that SQLite logging does not work with the skinny package, Twinseed depends on full `mlflow` instead.
- **The mapping:**

  | Twinseed | MLflow |
  | :--- | :--- |
  | A study | one experiment. The pilot and the held-out study are separate. Each CI job uses a throwaway SQLite file. |
  | A comparison | one parent run, tagged with the manifest digest, the declared difference, both variants' configurations and the protocol digest. The analysis's verdict is written back to it as metrics and a JSON artifact. |
  | A physical attempt, including a retry | one child run, created with `parent_run_id` and tagged with Twinseed's run ID, task, variant, repetition, attempt number and mode. A retry also carries a tag naming the attempt it supersedes. Its metrics are tokens, elapsed time, tool calls and pass; its artifacts are the patch, the tool events and the grader's report. |
  | Dataset lineage | `mlflow.log_input` of the task manifest on the parent run, with its Git path and commit as the source. The full SHA-256 goes in a tag, because a dataset digest holds at most 36 characters ([validation.py](https://github.com/mlflow/mlflow/blob/v3.18.1/mlflow/utils/validation.py)). |

- **The export is Twinseed's own.** It is sanitised JSON Lines built from `search_runs` and the run artifacts, keeping Twinseed's run ID and MLflow's run IDs as columns. The release check compares it with the report rebuilt from the ledger (guarantee 5).
- **Not used:**
  - a tracking server;
  - LLM judges;
  - `mlflow.genai.evaluate` as a runner;
  - `compare_evaluations`;
  - evaluation datasets;
  - online scorers;
  - MLflow traces as a source of tokens or tool events. Linking a trace to a run across Latticevine's process boundary is unverified, and the attempt record is the contract.

**Analysis and statistics**

- **DuckDB reads the ledger's JSON Lines directly.** It builds the pairs, the per-task means of the B-minus-A differences and the denominator audit.
- **The statistics are plain standard-library Python** (`random` with a recorded seed, `itertools`, `statistics`) over the 12 task-level numbers.
  - **The interval** is a studentized (bootstrap-t) task-level bootstrap, two-sided 95%, with its resample count and seed fixed in the protocol.
  - **The test** is Fisher's exact sign-flip test on the sum of the task differences, enumerating all 4,096 sign vectors. The number of non-zero tasks is reported beside each p-value.
  - **Endpoints are strict:** an endpoint exactly at zero or at the margin does not count.
- **What the frozen protocol states before the first held-out attempt:**
  - the minimum detectable effect for each outcome;
  - the margin, as the largest loss the owner would accept;
  - the token fields and the deduplication rule;
  - which infrastructure failures may void an attempt;
  - the fixed horizon;
  - that no task is dropped after results are seen.

  Its digest goes on the parent run (guarantee 6).

**Reporting**

- **Jinja2 renders one static HTML file,** with tables and inline SVG charts drawn by the template and no JavaScript library, so the report opens offline. Each task drills down to its pairs. Each attempt links to its patch, tool events and grader report.

**CI and release**

- **On every pull request and on `main`, GitHub Actions on `ubuntu-latest` runs:**
  - the quality gates;
  - the scripted suite, in which twelve scripted attempts must give exactly 3/6 for A and 4/6 for B in the ledger, MLflow and the report;
  - the six governance cases on doubles, including the deliberate duplicate;
  - task qualification;
  - the pinned `parcel-desk` schema test and cases file.
- **A separate, manually started release workflow** rebuilds the report from the archived export and checks that it reconciles with the ledger. It never runs the agent.
- **The live pilot and the held-out study run on the owner's Mac.** No self-hosted runner is used: GitHub says self-hosted runners "should almost never be used with public repositories" ([secure use](https://docs.github.com/en/actions/reference/security/secure-use)).
- **The quality gates:**
  - Ruff for format and lint;
  - mypy in strict mode;
  - pytest in strict mode;
  - `uv lock --check`;
  - `pip-audit`;
  - CodeQL for Python and for GitHub Actions;
  - Dependabot for `uv` and `github-actions`.

  The tools arrive with the scaffold sub-issue of `v0.1.0`, not before.

**This decision rules out:**

- an async runtime, or parallel attempts in the live study;
- NumPy, pandas or SciPy as direct dependencies;
- a tracking server, a database server or a web framework of Twinseed's own;
- LLM judges, and MLflow's GenAI evaluation as a runner or a verdict;
- mlflow-export-import as the source of the export;
- a paid or hosted model, and hosted sandboxes;
- live attempts on GitHub-hosted or self-hosted runners;
- models generated from `parcel-desk`'s schemas, and defining message fields in this repository;
- an agent loop of Twinseed's own;
- any check that trusts the agent's own report of what it did.

## Alternatives considered

- **The brief's proposal as written: adopted in large part.** Python, Pydantic, local containers with Git and pytest, MLflow with a local SQLite backend and the parent/child layout, MLflow dataset inputs with a hashed task manifest, DuckDB, and Jinja2 with HTML tables are kept. The evidence is in the context above. Five changes:
  - **asyncio is dropped,** because the study is serial by design (problem 4).
  - **NumPy is dropped** (problem 10).
  - **The export is Twinseed's own,** because MLflow's export tool regenerates IDs (problem 1).
  - **"A local model command" becomes a pinned OpenAI-compatible endpoint** with recorded settings (problem 3).
  - **"Embedded charts" become inline SVG** with no JavaScript library, so the report opens offline.
- **Building on Inspect AI:** not chosen. It would bring repetitions, sandboxes and logs. But its scorers run in the main process rather than the sandbox, so guarantee 3 would still be Twinseed's to build. Its `.eval` log would become a second record beside the ledger. Its AnyIO concurrency serves workloads Twinseed does not have. Its handling of errors and retries is adopted as a pattern.
- **Running tasks through Harbor:** not chosen. Its tasks are graded by a shell verifier writing a reward, and its default metric is a mean with no paired analysis. Its hosted sandbox integrations are not needed. Its error policy and its reference-and-do-nothing qualification are adopted.
- **The SWE-bench harness as the grader:** not chosen. It expects its own instance schema and repository images, at up to about 2,000 GB of cache at the instance level. Its grading guards are adopted.
- **MLflow GenAI evaluation as the engine, or `compare_evaluations` as the verdict:** not chosen (problem 2). If a GenAI view is wanted later, `evaluate` can run over stored traces with a code scorer that reads the grader's verdict, calling neither the agent nor an LLM.
- **mlflow-export-import for the export:** not chosen (problem 1).
- **The full `mlflow` package as the dependency:** kept as the fallback and as the optional UI extra. As the default it would add pandas, SciPy, scikit-learn, matplotlib and Flask to every installation of a tool that only logs and reads runs.
- **MLflow traces as the source of tokens and tool events:** not chosen. Cross-process linking is unverified, and the attempt record is the agreed contract.
- **Ollama as the runtime:**
  - Not chosen as the default; kept as the fallback.
  - Its OpenAI compatibility does not support `tool_choice`.
  - Its documentation gives two different default contexts.
  - LangChain's `ChatOllama` marks token usage as unsupported.
- **MLX-LM's server:** not chosen. Its own docs call it "not recommended for production".
- **LM Studio:** not chosen, because it is closed source.
- **Other models:**
  - **Qwen3.6-35B-A3B:** the fallback. Its thinking is on by default and it is multimodal.
  - **Devstral Small 2:** its local runtime support was flagged as unverified.
  - **gpt-oss-20b:** it needs the harmony format, which loses fidelity through chat completions.
  - **Qwen4-35B-A3B:** released this month, with no SWE-bench Verified on its card.
  - **Qwen3-Coder-Next:** too large for 48 GB.
- **A percentile bootstrap:** not chosen (problem 5).
- **Running the live study in GitHub Actions:** not possible at zero cost. Hosted jobs stop at 6 hours, and public macOS runners have 3 vCPU and 7 GB ([limits](https://docs.github.com/en/actions/reference/limits), [runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)). A self-hosted runner on a public repository is ruled out.
- **Plain temporary directories without containers:** not chosen, because live attempts run unreviewed model-written code.
- **Astral's `ty` as the type checker** (Harbor's choice): not chosen. mypy in strict mode is Inspect's choice and `parcel-desk`'s, so the trio keeps one checker.
- **`typer` for the command line** (SWE-bench's, Harbor's and Aider's choice): not chosen. The command line is a handful of subcommands, and `argparse` adds no dependency.

## Consequences

The decision gives Twinseed one plain record of truth with an independent grader. MLflow and the report are both rebuilt from it, and every pinned input is recorded. In return, MLflow is a second copy to keep in step, the live study depends on the owner's Mac and on two sibling projects, and the pass-rate comparison can detect only large effects.

### Positive

- Each guarantee in `docs/PRODUCT.md` has a component that enforces it:
  1. the manifest validator and the attempt record's report of what ran;
  2. qualification through the grader;
  3. the containerised grader, with its report-parsing rules;
  4. the case runner reading the writer's listing;
  5. the ledger, and the release check that rebuilds the report from it;
  6. the protocol digest on the parent run.
- **Everything except the live study runs on a GitHub-hosted Linux runner** with no model and no network beyond installing packages, so CI checks the evaluator on every change.
- **Few direct dependencies:** Pydantic, `jsonschema`, Jinja2, DuckDB, `mlflow-skinny` with its SQL extras, and pytest. A clean installation stays small.
- **The study's settings are all pinned and published:** the model file, runtime and serving settings, the seeds and the container limits.

### Trade-offs

- **MLflow is a second copy of the ledger,** and the two could disagree. Mitigation: guarantee 5 makes agreement a release check. The ledger stays the record of truth.
- **The skinny MLflow package with a local SQLite store is not shown working in any page opened.** Its README lists the SQL extras, and its note points to a remote server. Mitigation: the scaffold sub-issue tests it first and falls back to full `mlflow`.
- **The pass-rate comparison will usually be inconclusive.** At 12 tasks × 10 repetitions, the exact sign-flip test needs a true gain of about 18–20 points. A margin below about 16 points will usually leave a truly equal B unproven.
  - This is the owner's design, not reopened here.
  - Mitigation: the protocol states the detectable effects in advance, the token outcome carries more power, and the brief already makes an inconclusive result a valid release.
  - Revisit if the pilot shows larger effects or smaller variance than the simulation assumed.
- **The exact sign-flip test is conservative** (about 2.8% actual size at nominal 5%). It cannot reach p ≤ 0.05 when five or fewer tasks have a non-zero difference. Mitigation: report the number of non-zero tasks beside every p-value.
- **The live study depends on one machine whose throughput is unmeasured.** 240 attempts fit in 40 hours only if they average well under the ten-minute cap. Mitigation:
  - the pilot measures the mean attempt time first;
  - fallbacks are named, Q6_K and then Qwen3.6-35B-A3B with thinking off;
  - the protocol is frozen only after the pilot.
- **Seeds do not make local inference deterministic.** llama.cpp says logits may differ across batch sizes. Mitigation: one slot and no prompt cache. The repetitions measure the remaining variance rather than assume it away.
- **Twinseed depends on its siblings' unfinished work.** It needs:
  - `parcel-desk`'s `v0.1.0` tag, and the message schemas being recorded under its issue #10;
  - Latticevine's agent loop, failed-check setting and local model adapter, which must accept an OpenAI-compatible endpoint and report token usage;
  - Briarhedge's gateway and governance-case export.

  Mitigation: the first version runs only on the scripted driver and doubles, as the build guide orders. Each dependency is a separate phase gate in the roadmap.
- **The rounding-rule task needs amounts that `parcel-desk`'s application does not have.** It was an open question there. Mitigation: the task's start patch adds them, inside Twinseed, unless `parcel-desk` adds them first.
- **The held-out tasks are public before the study runs** (assumption A5). Mitigation: their digests are frozen in the protocol, and the pinned model's weights predate them. Later studies use new tasks.
- **Docker Desktop is a licensed product** and differs from Docker Engine on Linux. Mitigation: it is free for this use, the CI runs Docker Engine, and the container limits are recorded with each result.
- **Research coverage:**
  - **Not opened:** Microsoft Learn's evaluation-runs page (404; the identical Databricks page was used); NBER's PDF (403; the authors' working paper was used); SWE-bench's bash-only leaderboard (404).
  - **Partly read:** HAL's paper (the first 100,000 of about 188,000 characters).
  - **Uncertain until the pilot:** the chosen model's expected pass rate, its throughput on an M5 Pro, and whether llama.cpp parses its tool calls natively.

## Review notes

The challenge pass has not run yet. This section records what it changes.
