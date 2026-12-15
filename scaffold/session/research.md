# Research notes

Domain-peer research for Twinseed, 15 December 2026, done after the owner confirmed the playback in `scaffold/session/brief.md`.

**Method.** Six research passes ran in this session. Each one opened its sources itself, and every fact below carries the URL that was opened for it. Most pages were read through a fetch tool that summarises them. So I opened the figures the decisions lean on again in a browser and checked them against the page, and they matched:

- both OpenAI SWE-bench Verified posts;
- the Qwen3-Coder-30B-A3B model card;
- the llama.cpp server README and its function-calling notes;
- the Docker Desktop licence page;
- the Ubuntu runner image's tool list;
- pip-audit's README.

Anything summarised but not opened again is worded as the source states it, with no stronger claim. Pages that would not open are listed at the end.

**The core requirement being tested,** from the confirmed playback: compare two harness variants that differ in one declared behaviour, on the same tasks, with the model and budgets fixed. Grade every patch independently in a clean environment, account for every attempt, report pass rate and cost side by side with task-level uncertainty, and count committed effects from the writer's state rather than from the agent.

**How the peers were chosen.** Each peer runs coding agents on tasks and grades their output independently, and some also compare harness behaviour with the model held fixed. None was chosen for its stack: no peer uses MLflow or DuckDB. The fixed parts of the stack (Python, MLflow, DuckDB, pytest, GitHub Actions) are the owner's decision and are not reopened here. The research tests the open parts: the local model and runtime, the MLflow mapping, a second correct patch per task, the remaining libraries, and how the protocol must be written.

## Peers

### 1. SWE-bench evaluation harness

- **What it is:** the official package that grades model patches against SWE-bench task instances in Docker and reports resolved or unresolved. Python ≥3.10, v5.0.1 (17 Aug 2026). [pyproject.toml](https://github.com/SWE-bench/SWE-bench/blob/main/pyproject.toml), [CHANGELOG](https://github.com/SWE-bench/SWE-bench/blob/main/CHANGELOG.md)
- **Stack:**
  - Python with `docker`, GitPython, `unidiff`, `tenacity` and `typer`. [pyproject.toml](https://github.com/SWE-bench/SWE-bench/blob/main/pyproject.toml)
  - Three Docker image layers: base, environment and instance. [harness reference](https://github.com/SWE-bench/SWE-bench/blob/main/docs/reference/harness.md)
  - Results are plain files under `logs/evaluation/<run_id>/`, per instance: `report.json`, `test_output.txt`, `patch.diff`. There is no database. [evaluation guide](https://swebench.com/SWE-bench/guides/evaluation/)
- **Decisions that bear on the core requirement:**
  - **Grading is separate from the agent.** The agent hands over only a patch. Grading starts a fresh container from the instance image, applies the patch with `git apply` (falling back to `--3way`, then `--reject`), and applies the test patch from the evaluation script at grading time. A code comment says tests baked into the image would be "visible to anything with a shell". [run_evaluation.py](https://github.com/SWE-bench/SWE-bench/blob/main/swebench/harness/run_evaluation.py)
  - **Grading rules.** `FAIL_TO_PASS` tests must pass and `PASS_TO_PASS` tests must not regress, and a skipped `FAIL_TO_PASS` test counts as failed. [grading.py](https://github.com/SWE-bench/SWE-bench/blob/main/swebench/harness/grading.py)
  - **Two guards against a patch gaming the grader.** A run with no parsed results and no sign that the suite ran is invalid, not a pass. The test command's exit code is cross-checked against the parsed log, because a patch can print its own `PASSED` lines, for example from a `conftest.py` hook. [grading.py](https://github.com/SWE-bench/SWE-bench/blob/main/swebench/harness/grading.py)
  - **Qualification.** Gold patches can be replayed through the same harness (`--predictions_path gold`). [README](https://github.com/SWE-bench/SWE-bench/blob/main/README.md) The task checker validates only structure, such as required files and a non-empty `FAIL_TO_PASS`; it does not run base-fails and gold-passes. [checks.py](https://github.com/SWE-bench/SWE-bench/blob/main/swebench/task/checks.py)
  - **Infrastructure failures.** They are classified after the fact as "environment" or "ambiguous" and treated as advisory: flagged instances stay in the denominator. [infra_failure.py](https://github.com/SWE-bench/SWE-bench/blob/main/swebench/harness/infra_failure.py)
  - **Repetitions.** One prediction per instance; the report gives counts, with no interval. [evaluation guide](https://swebench.com/SWE-bench/guides/evaluation/)
- **Published lessons, and the users' pains they record:**
  - **Tests reject valid solutions.** In OpenAI's Verified annotation, 61.1% of samples were flagged "for unit tests that may unfairly mark valid solutions as incorrect", and 68.3% were filtered out in all. [Introducing SWE-bench Verified](https://openai.com/index/introducing-swe-bench-verified/) In February 2026 OpenAI audited 138 problems, a 27.6% subset. 59.4% had material issues: 35.5% had "narrow" tests that enforce implementation details and 18.8% had "wide" tests that check unspecified behaviour. [Why we no longer evaluate SWE-bench Verified](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/)
  - **The harness can matter more than the model.** The same OpenAI post reports GPT-4 on SWE-bench Lite ranging from 2.7% with an early RAG scaffold to 28.3% with CodeR. [Introducing SWE-bench Verified](https://openai.com/index/introducing-swe-bench-verified/)
  - **Verified is rated "Flawed".** Epoch AI rates it so, notes a reward-hack exploit that gave a perfect score, and lists statistical adequacy as "Not reviewed". [Epoch review](https://epoch.ai/benchmarks/swe-bench-verified/review)

### 2. Terminal-Bench 2.x on Harbor

- **What it is:**
  - **Terminal-Bench** is a benchmark of agent tasks in container environments. Version 2.1 revised 26 tasks to fix bugs, timeouts or reward hacking. [terminal-bench-2-1 README](https://github.com/harbor-framework/terminal-bench-2-1/blob/main/README.md)
  - **Harbor** is the framework that runs it: Python ≥3.12, Apache-2.0, v0.28.0. [Harbor pyproject.toml](https://github.com/harbor-framework/harbor/blob/main/pyproject.toml)
- **Stack:**
  - Python with `pydantic`, `typer`, `tenacity`, `jinja2`, `jsonschema` and `litellm`, built with uv. [Harbor pyproject.toml](https://github.com/harbor-framework/harbor/blob/main/pyproject.toml)
  - A task is `instruction.md`, `task.toml`, `environment/`, `solution/` and `tests/`, run in Docker or a hosted sandbox. [tasks overview](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/tasks/overview.mdx)
  - Each trial writes a JSON result holding timing, the exception, `n_input_tokens`, `n_cache_tokens`, `n_output_tokens`, `cost_usd` and `reward_valid`. [result.py](https://github.com/harbor-framework/harbor/blob/main/src/harbor/models/trial/result.py)
- **Decisions that bear on the core requirement:**
  - **Clean grading.** The verifier's tests are uploaded only after the agent has run. By default Harbor starts a fresh copy of the environment for verification, and the agent's filesystem changes are not inherited. [verifier.mdx](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/tasks/verifier.mdx)
  - **Qualification in CI.** On every changed task, the reference solution (`oracle`) must score exactly 1.0 and a do-nothing agent (`nop`) exactly 0.0. [TASK_REVIEW_AUTOMATION.md](https://github.com/harbor-framework/terminal-bench/blob/main/docs/TASK_REVIEW_AUTOMATION.md) Maintainers also run the oracle five times to catch a flaky task. [Terminal-Bench README](https://github.com/harbor-framework/terminal-bench/blob/main/README.md)
  - **An explicit error policy.** Each exception type is mapped to three flags: retry, grade, and whether the reward is valid. For example, an agent timeout is graded and valid; a sandbox build failure is retried and invalid. Invalid rewards leave both the numerator and the denominator. Retries default to zero. [error-classification.mdx](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/jobs/error-classification.mdx), [configs.mdx](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/jobs/configs.mdx)
  - **Repetitions.** `-k` attempts per task, and leaderboard submissions need "at least 5 trials per task". The default metric is the mean reward, with no interval. [terminal-bench-2-1 README](https://github.com/harbor-framework/terminal-bench-2-1/blob/main/README.md), [metrics.mdx](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/datasets/metrics.mdx)
  - **Re-grading without the agent.** `regrade` runs an updated verifier on recorded outputs without running the agent again. [regrade.mdx](https://github.com/harbor-framework/harbor/blob/main/docs-mintlify/jobs/regrade.mdx)
  - **Grading the result, not the method.** The task guidelines say to grade the final result rather than the approach, and warn against overspecified tests. [task-guidelines.md](https://github.com/harbor-framework/terminal-bench/blob/main/docs/task-guidelines.md) Reviewers' issue categories include "overspecified tests" and "flaky oracle". [AGENTS.md](https://github.com/harbor-framework/terminal-bench/blob/main/AGENTS.md)
- **Published lessons:**
  - **Flaky oracles and timing-sensitive verifiers stay open problems,** for example issue titles "wal-recovery-ordering: flaky oracle" ([#2973](https://github.com/harbor-framework/terminal-bench/issues/2973)) and "batch size 1 makes latency grading flaky" ([#2530](https://github.com/harbor-framework/terminal-bench/issues/2530)). Only the titles were read.
  - **Verifier fixes re-grade saved artifacts.** Fixing "overly strict grading, reward exploits, or flakes" bumps the task's minor version, and saved artifacts are graded again. [CONTRIBUTING.md](https://github.com/harbor-framework/terminal-bench/blob/main/CONTRIBUTING.md)

### 3. Inspect AI

- **What it is:** the UK AI Security Institute's open-source framework for LLM and agent evaluations. MIT, Python ≥3.11, latest release 0.3.297 (9 Dec 2026). [Inspect](https://inspect.aisi.org.uk/), [pyproject.toml](https://github.com/UKGovernmentBEIS/inspect_ai/blob/main/pyproject.toml), [CHANGELOG](https://github.com/UKGovernmentBEIS/inspect_ai/blob/main/CHANGELOG.md)
- **Stack:**
  - AnyIO on asyncio, built for many concurrent model calls. [parallelism](https://inspect.aisi.org.uk/parallelism.html)
  - Pydantic and NumPy are runtime dependencies. [pyproject.toml](https://github.com/UKGovernmentBEIS/inspect_ai/blob/main/pyproject.toml)
  - Sandboxes are `docker` or `local`, with more providers through extensions. [sandboxing](https://inspect.aisi.org.uk/sandboxing.html)
  - Logs are compressed `.eval` files. [eval logs](https://inspect.aisi.org.uk/eval-logs.html)
- **Decisions that bear on the core requirement:**
  - **Repetitions.** Repetitions ("epochs") are reduced per sample, by `mean` by default, before metrics run. That is the same shape as Twinseed's per-task average. [metrics](https://inspect.aisi.org.uk/metrics.html)
  - **Errors are separate from scores.** Errored samples are not scored by default. `fail_on_error` takes a count or a proportion. `retry_on_error` keeps the original errors, and the page warns that retried samples can shift the distribution. [handling errors](https://inspect.aisi.org.uk/handling-errors.html)
  - **Uncertainty.** A clustered standard error, `stderr(cluster=...)`, and a seedable `bootstrap_stderr` are available. No sign-flip or permutation test was found on the metrics page. [metrics](https://inspect.aisi.org.uk/metrics.html)
  - **Usage per sample.** Each sample records `model_usage`, `total_time` and `working_time`, plus `error`, `limit` and `retries` columns. [dataframe](https://inspect.aisi.org.uk/dataframe.html)
  - **Re-scoring offline.** `inspect score` scores a stored log again. [scoring workflow](https://inspect.aisi.org.uk/scoring-workflow.html)
  - **The grader is not isolated.** Scorers run in the main process, and only `sandbox()` calls reach the container. Isolating the grader is left to the evaluation's author. [sandboxing](https://inspect.aisi.org.uk/sandboxing.html)
- **Published lessons:**
  - **Cost accounting is easy to get wrong.** A provider that reports no usage now fails a sample under a cost limit (0.3.296). One provider's reasoning tokens were missing from output tokens and made limits and cost undercount. [CHANGELOG](https://github.com/UKGovernmentBEIS/inspect_ai/blob/main/CHANGELOG.md)

### 4. HAL and hal-harness

- **What it is:** Princeton's Holistic Agent Leaderboard, a cost-aware third-party leaderboard, with the harness that ran it. [HAL](https://hal.cs.princeton.edu/) The harness README says results are no longer updated through it. [README](https://github.com/princeton-pli/hal-harness/blob/main/README.md)
- **Stack:** Python ≥3.11 with Weave for traces and cost, Docker or Azure VMs for execution, and plain JSON and JSONL run files that record `total_cost`, `total_usage` and wall-clock times per task. [pyproject.toml](https://github.com/princeton-pli/hal-harness/blob/main/pyproject.toml), [base_benchmark.py](https://github.com/princeton-pli/hal-harness/blob/main/hal/benchmarks/base_benchmark.py)
- **Decisions that bear on the core requirement:**
  - **The grader's answers are withheld.** Ground-truth keys are stripped before the agent sees a task, and grading is a separate step after every output is collected. [base_benchmark.py](https://github.com/princeton-pli/hal-harness/blob/main/hal/benchmarks/base_benchmark.py)
  - **Failed tasks are recorded and can be rerun.** A failed task is recorded as a string starting "ERROR" and can be rerun with `--continue_run`. [agent_runner.py](https://github.com/princeton-pli/hal-harness/blob/main/hal/agent_runner.py)
  - **Cost beside accuracy.** The leaderboard shows cost-accuracy Pareto frontiers. [HAL](https://hal.cs.princeton.edu/)
- **Published lessons,** from the HAL paper. The first 100,000 of about 188,000 characters were read. [arXiv 2510.11977](https://arxiv.org/html/2510.11977)
  - **Cost can differ far more than accuracy.** On one benchmark, one scaffold and model pair cost $171 and another $1,577, about nine times as much, for roughly two points of accuracy.
  - **More reasoning effort often did not help.** Higher reasoning effort gave equal or lower accuracy in 21 of 36 combinations.
  - **Infrastructure caused many failures.** About 40% of failed tasks met an environmental barrier, and providers swapped weights or quantisation.
  - **Prices move.** Price volatility makes cost comparisons unstable, so prices are dated.

### 5. Aider's benchmark harness

- **What it is:** the `benchmark/` directory of the Aider coding assistant. It runs exercises against a model and is "intended to be run inside a docker container". [benchmark README](https://github.com/Aider-AI/aider/tree/main/benchmark)
- **Stack:** Python, with a Docker image and a 12 GB memory cap. [docker.sh](https://raw.githubusercontent.com/Aider-AI/aider/main/benchmark/docker.sh), [Dockerfile](https://raw.githubusercontent.com/Aider-AI/aider/main/benchmark/Dockerfile) Each run writes a YAML report with:
  - `pass_rate_1`, `pass_rate_2`, `percent_cases_well_formed` and malformed-response counts;
  - `test_timeouts` and `exhausted_context_windows`;
  - `seconds_per_case`, `total_cost` and `commit_hash`.

  Source: [benchmark README](https://raw.githubusercontent.com/Aider-AI/aider/main/benchmark/README.md)
- **Decisions that bear on the core requirement:**
  - **It is the closest precedent for one harness behaviour varied with the model fixed.** The edit format (`--edit-format`) is changed while the model stays the same. [benchmark README](https://github.com/Aider-AI/aider/tree/main/benchmark)
  - **Test output is fed back for a second try.** By default (`--tries 2`) failing test output goes back to the model. Today the whole output is sent, with only timings and temporary paths removed, and tests are copied back in before each run so the model cannot alter them. [benchmark.py](https://raw.githubusercontent.com/Aider-AI/aider/main/benchmark/benchmark.py)
  - **An earlier version truncated the start of the log.** A 2023 post says the second try received "the first 50 lines of test errors", the same shape as Twinseed's variant A. [2023 benchmarks post](https://aider.chat/2023/07/02/benchmarks.html)
  - **Timeouts count as failures.** A 180-second test timeout counts as a failed try. [benchmark.py](https://raw.githubusercontent.com/Aider-AI/aider/main/benchmark/benchmark.py)
- **Published lessons, and the users' pains they record:**
  - **"Details matter with open source models".** The same Qwen 2.5 Coder 32B scored from 72.2% to 51.9% across quantisation, provider and context window. Ollama's 2k default context "silently discards data", and one provider's endpoint scored 0.5%. [quantization post](https://aider.chat/2024/11/21/quantization.html)
  - **Variance is mostly assumed, not measured.** Most results are single runs with an expected ±1–2% variance; one configuration was repeated ten times. [quantization post](https://aider.chat/2024/11/21/quantization.html), [2023 benchmarks post](https://aider.chat/2023/07/02/benchmarks.html)

### 6. SWE-agent and mini-swe-agent

- **What it is:** Princeton and Stanford's agent built around a designed agent-computer interface. Its README now recommends its successor, mini-swe-agent. [SWE-agent README](https://raw.githubusercontent.com/SWE-agent/SWE-agent/main/README.md)
- **Stack:** Python ≥3.11 with Pydantic, `litellm` and SWE-ReX, which runs a shell session in a Docker container. Trajectories are written as JSON per instance. [pyproject.toml](https://raw.githubusercontent.com/SWE-agent/SWE-agent/main/pyproject.toml), [architecture](https://raw.githubusercontent.com/SWE-agent/SWE-agent/main/docs/background/architecture.md), [trajectories](https://raw.githubusercontent.com/SWE-agent/SWE-agent/main/docs/usage/trajectories.md) mini-swe-agent uses Pydantic and Jinja2, and hands its predictions to the SWE-bench harness for grading. [mini-swe-agent pyproject.toml](https://raw.githubusercontent.com/SWE-agent/mini-swe-agent/main/pyproject.toml), [swebench usage](https://raw.githubusercontent.com/SWE-agent/mini-swe-agent/main/docs/usage/swebench.md)
- **Decisions that bear on the core requirement.** The paper ablated interface designs with GPT-4 Turbo held fixed, on SWE-bench Lite's 300 tasks, against a full score of 18.0% resolved. [arXiv 2405.15793 v3](https://arxiv.org/html/2405.15793v3)

  | Interface change | Resolved |
  | :--- | :--- |
  | Full SWE-agent | 18.0% |
  | Editing without the linter | 15.0% |
  | Iterative search instead of summarised search | 12.0% |
  | File viewer window of 30 lines | 14.3% |
  | Full-file viewer | 12.7% |

  No ablation of test-output summarisation was found. mini-swe-agent shows the first and last 5,000 characters of long output, which is head-and-tail truncation, with no measured effect in its docs. [default.yaml](https://raw.githubusercontent.com/SWE-agent/mini-swe-agent/main/src/minisweagent/config/default.yaml)
- **Budgets.** The paper used a $4 cap per instance. A run that hit it after editing was submitted and graded; one without edits counted as unresolved. [arXiv 2405.15793 v3](https://arxiv.org/html/2405.15793v3)
- **Published lessons.** Six runs on Lite gave 17.94 ± 0.49% resolved, with pass@6 at 32.67%. Per-instance outcomes "can change considerably" between runs, even when the mean barely moves. [arXiv 2405.15793 v3](https://arxiv.org/html/2405.15793v3)

## Sources for the open decisions

These are not peers. They are the current documentation behind each decision the owner left open.

### MLflow, for the run mapping

- **Version and licence.** MLflow 3.18.1 was released on 9 December 2026, under Apache-2.0, for Python ≥3.10. `master` already requires Python 3.11. [PyPI](https://pypi.org/project/mlflow/), [pyproject at v3.18.1](https://github.com/mlflow/mlflow/blob/v3.18.1/pyproject.toml), [pyproject on master](https://github.com/mlflow/mlflow/blob/master/pyproject.toml)
- **Backend store.**
  - SQLite has been the default backend since 3.7.0.
  - Since 3.13.0, a local file-system tracking store "now raises an error by default".
  - The file store is "in maintenance mode".

  Sources: [CHANGELOG at v3.18.1](https://github.com/mlflow/mlflow/blob/v3.18.1/CHANGELOG.md), [backend store](https://mlflow.org/docs/latest/self-hosting/architecture/backend-store/). The brief's "local SQLite backend and artifact directory" is the supported path.
- **GenAI evaluation is organised around traces and assessments inside an evaluation run.**
  - `mlflow.genai.evaluate(data, scorers, predict_fn=None, ...)` writes one trace per row to an ordinary MLflow run. [API reference](https://mlflow.org/docs/latest/api_reference/python_api/mlflow.genai.html), [evaluation runs](https://docs.databricks.com/aws/en/mlflow3/genai/eval-monitor/concepts/evaluation-runs)
  - With `predict_fn` it makes N+1 calls; the extra one checks tracing. [FAQ](https://mlflow.org/docs/latest/genai/eval-monitor/faq/)
  - Code-based scorers need no LLM. [custom scorers](https://mlflow.org/docs/latest/genai/eval-monitor/scorers/custom/)
- **MLflow's own example for repeated trials uses a parent run with nested runs:** "Run the same evaluation several times as nested runs". [evaluation examples](https://mlflow.org/docs/latest/genai/eval-monitor/running-evaluation/eval-examples/)
- **`compare_evaluations` cannot serve as the verdict.**
  - It is experimental in 3.18.0.
  - It pairs rows by request ID or by a hash of their inputs, and it excludes rows "whose key appears more than once in a run". Ten repetitions of a task would therefore not pair.
  - It compares one run with one run.

  Source: [comparing evaluation runs](https://mlflow.org/docs/latest/genai/eval-monitor/comparing-evaluation-runs/)
- **Evaluation datasets and online code scorers need a server.** Evaluation datasets "require an MLflow Tracking Server with a SQL backend". [datasets](https://mlflow.org/docs/latest/genai/datasets/) Online code-based scorers need a SQL backend, a Docker daemon and one server replica. [3.18.0 release](https://mlflow.org/releases/3.18.0/)
- **Classic tracking supports the brief's layout.**
  - `start_run(..., nested=False, parent_run_id=None, tags=None)` exists, and `mlflow.parentRunId` marks the children. [Python API](https://mlflow.org/docs/latest/api_reference/python_api/mlflow.html), [tracking API](https://mlflow.org/docs/latest/ml/tracking/tracking-api/)
  - `log_input(dataset, context, tags)` exists, and a dataset carries a digest and a source. [Python API](https://mlflow.org/docs/latest/api_reference/python_api/mlflow.html), [datasets](https://mlflow.org/docs/latest/ml/dataset/)
  - A dataset digest holds at most 36 characters (`MAX_DATASET_DIGEST_SIZE = 36`), so a full SHA-256 belongs in a tag (`MAX_TAG_VAL_LENGTH = 8000`). [validation.py](https://github.com/mlflow/mlflow/blob/v3.18.1/mlflow/utils/validation.py)
- **Tracing.** A trace made inside a run is linked to that run automatically. [tracing FAQ](https://mlflow.org/docs/latest/genai/tracing/faq/) LangGraph autologging records token usage. [LangGraph integration](https://mlflow.org/docs/latest/genai/tracing/integrations/listing/langgraph/) No page opened shows a trace being linked to a run when the graph runs in another process.
- **Export does not keep IDs.**
  - mlflow-export-import keeps no run IDs on import: "System attributes by definition cannot be preserved". The originals survive only as tags. [README_governance](https://github.com/mlflow/mlflow-export-import/blob/master/README_governance.md)
  - Its README says "Last updated: 2024-05-10". [README](https://github.com/mlflow/mlflow-export-import/blob/master/README.md)
  - `search_runs` returns a pandas DataFrame with run IDs as columns. [Python API](https://mlflow.org/docs/latest/api_reference/python_api/mlflow.html)
- **The GenAI setup docs assume a running server:** "must first start the MLflow server". [connect environment](https://mlflow.org/docs/latest/genai/getting-started/connect-environment/) A local SQLite file logs runs without one. [local database tutorial](https://mlflow.org/docs/latest/ml/tracking/tutorials/local-database/)

### The local model and inference runtime

- **Qwen3-Coder-30B-A3B-Instruct:**
  - Apache-2.0; 30.5B parameters in total and 3.3B active; 262,144-token native context.
  - "supports only non-thinking mode".
  - "excels in tool calling".
  - Recommended sampling: temperature 0.7, top_p 0.8, top_k 20, repetition_penalty 1.05.

  Source: [model card](https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct)
  - Unsloth's GGUF quantisations measure 18.6 GB at Q4_K_M, 25.1 GB at Q6_K and 32.5 GB at Q8_0. [Unsloth GGUF](https://huggingface.co/unsloth/Qwen3-Coder-30B-A3B-Instruct-GGUF)
  - Independent scores are modest: Terminal-Bench Hard 15.2% (an aggregator). [Artificial Analysis](https://artificialanalysis.ai/models/qwen3-coder-30b-a3b-instruct) A bash-only SWE-bench Verified pass@1 of 33.2% comes from an author's blog that does not state its harness. [blog](https://rdolmedo.github.io/blogs/minicoder.html)
- **Other candidates.** Every headline score below is vendor-reported on a different harness, so none is comparable with another.
  - **Qwen3.6-35B-A3B:** Apache-2.0, 3B active. Thinking is on by default. Vendor SWE-bench Verified 73.4. Unsloth UD-Q4_K_M is 22.1 GB. [model card](https://huggingface.co/Qwen/Qwen3.6-35B-A3B), [Unsloth GGUF](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF)
  - **Qwen3-Coder-Next:** 80B parameters, too large for 48 GB. [model card](https://huggingface.co/Qwen/Qwen3-Coder-Next)
  - **Devstral Small 2 (24B):** vendor 68.0. Unsloth's page said its local runtime support "may not be accurate". [model card](https://huggingface.co/mistralai/Devstral-Small-2-24B-Instruct-2512), [Unsloth GGUF](https://huggingface.co/unsloth/Devstral-Small-2-24B-Instruct-2512-GGUF)
  - **gpt-oss-20b:** it needs the harmony format. An independent reproduction matched its scores only with a native harness that avoids the lossy chat-completions conversion. [model card](https://huggingface.co/openai/gpt-oss-20b), [arXiv 2604.00362](https://arxiv.org/abs/2604.00362)
  - **Qwen4-35B-A3B:** released in early December 2026; its card lists no SWE-bench Verified score. [model card](https://huggingface.co/Qwen/Qwen4-35B-A3B)
- **llama.cpp `llama-server`** (MIT, v1.1.1, 4 Dec 2026):
  - It has an OpenAI-style `/v1/chat/completions`, and each response carries `usage` with `prompt_tokens` and `completion_tokens`.
  - `seed` defaults to `-1`, a random seed.
  - `cache_prompt` is on by default, and "enabling this option can cause nondeterministic results".

  Source: [server README](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

  Tool calling needs `--jinja`. An unrecognised template falls back to "Chat format: Generic", which "may consume more tokens". The native handler list names Qwen 2.5 Coder, not Qwen3-Coder. [function calling](https://github.com/ggml-org/llama.cpp/blob/master/docs/function-calling.md)
- **Ollama** (MIT, v0.40.22):
  - Its OpenAI compatibility supports `tools` and `seed` but not `tool_choice`. [OpenAI compatibility](https://raw.githubusercontent.com/ollama/ollama/main/docs/api/openai-compatibility.mdx)
  - `/api/tags` returns each model's digest. [API](https://raw.githubusercontent.com/ollama/ollama/main/docs/api.md)
  - Its docs disagree on the default context: 2048 in [modelfile](https://raw.githubusercontent.com/ollama/ollama/main/docs/modelfile.mdx), and 32k at this memory size in [context length](https://docs.ollama.com/context-length).
- **MLX-LM** is MIT, and its server docs say "not recommended for production". [SERVER.md](https://raw.githubusercontent.com/ml-explore/mlx-lm/main/mlx_lm/SERVER.md) **LM Studio** is closed source. [terms](https://lmstudio.ai/terms)
- **LangChain, which Latticevine's adapter would use:**
  - `ChatOpenAI` takes a `base_url`, supports `bind_tools`, and reports `usage_metadata`. Reasoning content from other providers is "not extracted or preserved". [ChatOpenAI](https://docs.langchain.com/oss/python/integrations/chat/openai)
  - `ChatOllama` marks token usage as not supported. [ChatOllama](https://docs.langchain.com/oss/python/integrations/chat/ollama)
- **Throughput.** Only community figures exist:
  - Qwen3-Coder-30B-A3B at 8-bit on an M4 Max generated 77 tokens/s at 1k context and 65 at 4k, with a peak memory of about 31 GB. [oMLX benchmark](https://omlx.ai/benchmarks/33p3zk6m)
  - llama.cpp's Apple Silicon table gives an M5 Pro about 67 tokens/s for Llama-7B Q4_0, against 83 for an M4 Max. [llama.cpp discussion 4167](https://github.com/ggml-org/llama.cpp/discussions/4167)
  - No measurement on an M5 Pro with 48 GB was found.
- **Quantisation.** The evidence is thin:
  - Aider: Q4_K_M 66.9% against about 72% at BF16, for Qwen 2.5 Coder 32B. [quantization post](https://aider.chat/2024/11/21/quantization.html)
  - The ranking of 4-bit against 8-bit flips with the prompt and the scoring, in small non-coding models. [arXiv 2610.07781](https://arxiv.org/abs/2610.07781)
- **GitHub-hosted runners.**
  - Jobs are capped at 6 hours. [limits](https://docs.github.com/en/actions/reference/limits)
  - Public-repository macOS arm64 runners have 3 vCPU and 7 GB. [runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
  - Self-hosted runners "should almost never be used with public repositories". [secure use](https://docs.github.com/en/actions/reference/security/secure-use)
  - The Ubuntu 24.04 image ships Docker Client and Server 28.0.4. [runner image](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2404-Readme.md)
- **Docker Desktop** is free for personal use and for non-commercial open-source projects. [Docker Desktop licence](https://docs.docker.com/subscription-billing/desktop-license/)

### Statistics and the 2607.22585 preprint

**The preprint, read in full.** [arXiv 2607.22585 v1](https://arxiv.org/html/2607.22585v1), "The Scaffold Effect in Coding Agents", 8 June 2026.

- **What it compared.** It ran three whole harnesses (Goose, OpenCode, OpenHands-SDK) on **two** models (Qwen 3.6 Plus and MiniMax M2.5), over 50 Terminal-Bench Pro tasks. That is 300 trials: **one trial per task** in each cell.
- **Unequal limits.** Goose and OpenHands-SDK were capped at 40 turns. OpenCode had no turn cap, only the 900-second wall-time limit.
- **Unequal token fields.** Goose's tokens come from a total-only field. The other two report prompt, completion and cached tokens.
- **The often-quoted 40-fold figure is the most extreme pair.** It compares OpenCode with Goose, at 40.8× and 41.9× (OpenHands-SDK against Goose is 22.8–29.9×).
- **The metric is tokens per *solved* task:** a cell's total tokens divided by its solves, not tokens per attempt.
- **Pass-rate differences were 0 to 8 points.** The largest has a 95% interval of [−18.0, 0.0], an endpoint exactly at zero.
- **Confounds.** The authors state both asymmetries and argue that neither drives the gap, but they ran no matched-cap or matched-accounting check. The size of the confound is unmeasured.
- **The earlier read was mostly right:** one trial per task, and the most extreme pair, both confirmed. It was wrong about "one model", and it missed that the metric is per solved task.
- **What it supports:** reporting tokens beside pass rate, because a harness change can move cost far more than pass rate.
- **What it does not support:** using it as a template for this study. It has no repetitions, compares whole harnesses rather than one change, uses unequal budgets and token fields, and gives intervals per cell rather than for the paired difference.

**Paired and clustered inference.**

- **Miller,** [arXiv 2411.00640](https://arxiv.org/html/2411.00640v1):
  - Compute standard errors from question-level means, because a pooled error across repeated answers "will be inconsistent".
  - Pairing lowers variance by the covariance term.
  - More repetitions per question can remove at most part of the variance.
  - Do not lower the temperature to reduce variance.
  - Its minimum-detectable-effect formula (Eq. 10) is a large-sample normal approximation.
- **METR,** [arXiv 2503.14499 v3](https://arxiv.org/html/2503.14499v3), bootstraps hierarchically "over task families, then tasks, then runs". That supports resampling tasks with their repetitions together.
- **Mustahsan et al.,** [arXiv 2512.06710](https://arxiv.org/html/2512.06710), measured the share of variance between tasks (intraclass correlation) at 0.30–0.77 on agent benchmarks. For a fixed budget, more tasks lower the standard error more than more trials do.
- **Bjarnason et al.,** [arXiv 2602.07150 v2](https://arxiv.org/html/2602.07150v2), ran ten runs per configuration on SWE-bench Verified. Single-run pass@1 moved 2.2–6.0 points "even at temperature 0".

**Small samples and few clusters.**

- **Bowyer et al.,** [arXiv 2503.01747](https://arxiv.org/html/2503.01747), show that CLT and percentile-bootstrap intervals under-cover at small N. For paired comparisons, "all non-Bayesian methods severely underperform" there.
- **Cameron, Gelbach and Miller,** [NBER t0344](https://www.nber.org/papers/t0344), with the full text from the authors' [working paper](https://repec.dss.ucdavis.edu/files/QpaWYKbXUsANCptT7guxmWaK/06-21.pdf):
  - With few clusters, standard tests "can over-reject".
  - The studentized (bootstrap-t) method gives an asymptotic refinement that the percentile method does not.
  - Rademacher sign weights have 2^G combinations.
- **Hemerik and Goeman,** [arXiv 1912.02633](https://arxiv.org/html/1912.02633), describe the exact sign-flip test:
  - It flips the signs of independent paired differences that are symmetric under the null, using the sum as its statistic. It goes back to Fisher.
  - It enumerates 2^n sign vectors, 4,096 for 12 tasks.
  - Its size is at most α, and the smallest p-value is 1/|G|.
- **Fixed horizon.** A fixed-horizon test loses its error control if the sample size depends on interim looks. [NeurIPS 2026 poster 172171](https://neurips.cc/virtual/2026/loc/paris/172171)
- **Fagerland et al.** [Europe PMC full text](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC3716987/fullTextXML): the exact conditional McNemar test's type I error is "low and barely above 3%". Exact paired tests on few units are conservative.

**Noise and tokens in agentic coding.**

- **Anthropic** found that infrastructure settings alone moved Terminal-Bench 2.0 by 6 points, and that infrastructure error rates ran from 5.8% to 0.5% depending on resource limits. It recommends treating resource configuration as "a first-class experimental variable". [infrastructure noise](https://www.anthropic.com/research/infrastructure-noise)
- **Anthropic, separately:**
  - Each trial should start clean, because shared state makes trials "not independent".
  - A reference solution proves a task is solvable.
  - CORE-Bench scores went from 42% to 95% once grading bugs were fixed.

  Source: [demystifying evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
- **de la Rubia and Pafka,** [arXiv 2609.33812](https://arxiv.org/html/2609.33812):
  - Run-to-run variance exceeded the differences between agent-model pairings.
  - A comparison fixed in advance should be "sized on the smallest difference that would change a decision".
  - Token logs repeat messages and must be deduplicated by message ID.
  - Reasoning tokens are reported apart from output tokens.
- **OpenAI** found about 30% of SWE-Bench Pro tasks broken, through overly strict tests, underspecified prompts, low-coverage tests and misleading prompts. [separating signal from noise](https://openai.com/index/separating-signal-from-noise-coding-evaluations/) The earlier notes cited this page for run-to-run variance. It is about task validity, not variance.
- **METR**'s "Algorithmic vs. Holistic Evaluation" post found 38% of runs passed maintainers' tests, yet none of the 15 reviewed pull requests was mergeable as-is. A test-based pass rate does not mean mergeable code. [METR blog](https://metr.org/blog/2025-08-12-research-update-towards-reconciling-slowdown-with-time-horizons/)

**My own computation.** It uses Python's standard library only, with seed 20261215. The model: 12 tasks, base pass rates uniform on 0.1–0.9, ten independent paired repetitions, and either a constant shift or effects that vary by task (τ = 0.10).

- **Smallest pass-rate gain detected with 80% power at two-sided 5%:**

  | Test | Effect detected | False-positive rate under no effect |
  | :--- | :--- | :--- |
  | Exact sign-flip test | about 18.5 points (20 with varying effects) | 2.7–2.9% |
  | Percentile bootstrap, "excludes zero" | about 15.5–17.5 points | 7.7–9.0%, so not comparable |

  At a true 10-point gain, the sign-flip test's power is about 0.29.
- **Tokens:** the sign-flip test reaches 80% power at a true mean of about 0.9 times the standard deviation of the 12 task-level token differences. That deviation comes from the pilot.
- **Coverage of a nominal 95% interval:** the task-level percentile bootstrap covered 90–91%, and its lower bound was crossed 4–5% of the time instead of 2.5%. The studentized bootstrap covered 94–95%, and a t-interval with 11 degrees of freedom 95%.
- **Margins:** when B truly equals A, the percentile interval's lower bound clears −16 points only 80% of the time. A smaller margin will usually give "inconclusive".
- **Zero task differences:** a task whose difference is zero cannot change the sign-flip p-value. With m non-zero tasks the smallest two-sided p is 2/2^m, so with five or fewer non-zero tasks p ≤ 0.05 cannot be reached. Under no effect, 2.5 of 12 tasks had a zero difference on average.
- **Limits:** the simulation assumes uniform base rates and independent repetitions. It did not simulate token distributions or BCa intervals.

## Synthesis

### 1. Where the peers converge

- **Grading happens out of the agent's reach, in a fresh environment, with the tests brought in only at grading time.** SWE-bench applies the test patch in the evaluation script, and Harbor uploads `tests/` into a fresh copy of the environment. Aider copies the tests back in before each run, and HAL strips ground truth from the task. Inspect is the exception: it leaves isolation to the evaluation's author.
- **A task qualifies when its reference solution passes through the same grader and doing nothing fails.** Harbor's CI requires `oracle` = 1.0 and `nop` = 0.0. SWE-bench replays gold patches.
- **Graders guard against gaming.** SWE-bench cross-checks the exit code against the parsed log, treats an empty parse with no sign the suite ran as invalid, and counts a skipped `FAIL_TO_PASS` test as a failure.
- **Infrastructure errors are kept apart from task failures, under a written policy.**
  - Harbor maps each error to retry, grade and valid flags.
  - Inspect keeps the original errors when it retries and warns that retries shift the distribution.
  - Timeouts and exhausted budgets count as failures in Aider, SWE-agent and Harbor.
- **Every trial records tokens, cost and time.** Harbor's `TrialResult`, Inspect's `model_usage`, HAL's `total_cost` and Aider's `total_cost` and `seconds_per_case` all do. HAL plots cost beside accuracy.
- **The record of truth is plain files, and stored outputs can be graded again without the agent.** SWE-bench, Harbor, HAL, Aider and SWE-agent all write JSON, JSONL or log directories. Harbor's `regrade` and Inspect's `score` re-grade from them.
- **Docker isolates the work in all six peers.** Pydantic carries configuration and results in Harbor, Inspect, SWE-agent and mini-swe-agent.
- **Serving settings are part of the result.** Aider measured a 20-point swing from quantisation, provider and context. HAL saw providers swap weights.

**Where every peer falls short of Twinseed's core requirement.**

- **No peer reports a paired test or a task-level interval for a difference between variants.** Inspect offers a clustered standard error.
- **Repetition is thin.** SWE-bench and Aider usually run one trial, and Harbor reports a plain mean over k trials.
- **No peer automatically checks that its tests accept a second correct solution.** Terminal-Bench relies on reviewers and an LLM rubric.

This gap is Twinseed's reason to exist.

### 2. Where the brief's stack diverges, and whether that is justified

- **MLflow, fixed by the owner.** No peer uses MLflow; all keep plain files.
  - **What the evidence supports:** keep the brief's own JSON Lines event log as the record of truth, and log MLflow from it.
  - **The brief's layout holds in current MLflow:** one experiment per study, a parent run per comparison and a child run per physical attempt. It matches MLflow's own repeated-trials example.
  - **Changes from the brief:**
    - `mlflow.genai.evaluate` is not the engine, because its extra call would be an unrecorded attempt.
    - `compare_evaluations` is not the verdict, because it drops repeated keys.
    - No evaluation datasets, because they need a server.
    - Twinseed builds the export itself from `search_runs`, because mlflow-export-import does not keep run IDs.
    - Token counts come from the attempt record, not from MLflow traces. Linking a trace across Latticevine's process boundary is unverified.
- **DuckDB, fixed by the owner.** No peer uses it. It reads JSON Lines directly. The analysis it joins is small.
- **asyncio, proposed.** Inspect and Harbor need async because they run many API calls at once. Twinseed's study is serial by design: one local model with one inference slot, A and B interleaved, and up to 40 hours of *serial* agent time. CI runs 12 scripted attempts and six cases.
  - **Position:** drop asyncio, and use synchronous code with subprocess timeouts. Concurrency would add nondeterminism (llama.cpp warns about it) and buy nothing.
- **Pydantic, proposed.** Keep it for the experiment manifest, the task files and the internal records. The peers converge on it, and the v0.1.0 rule "changing two experimental factors fails validation" is a validation rule.
  - Shared messages from `parcel-desk` are validated with `jsonschema` against the pinned schemas. That is the conformance route `parcel-desk` gives its consumers, and it avoids generated models that could drift.
- **Local containers with Git, proposed.** Keep them. All six peers isolate in Docker.
  - Aider runs in a container because model-written code is unreviewed, and Twinseed's live attempts run model-written code.
  - Harbor's fresh verifier environment is the pattern for Twinseed's grader.
  - Docker Desktop is free for personal and non-commercial open-source use, and the Ubuntu runner image ships Docker.
  - Drive Docker and Git through their command lines. SWE-bench's `docker` Python SDK is not needed for `run`, `cp` and `rm`.
- **NumPy, proposed.** Drop it as a direct dependency.
  - The inference runs on 12 task-level numbers, and the exact test enumerates 4,096 sign vectors.
  - The standard library does both, and my simulation used nothing else.
  - Inspect and HAL depend on NumPy for far larger workloads.
- **Jinja2 with embedded charts, proposed.** Keep Jinja2, which Harbor and mini-swe-agent use. Draw the charts as inline SVG from the template, with no JavaScript library, so the report is one static file that opens offline.
- **"A local model command", proposed.** Make it an OpenAI-compatible endpoint served by llama.cpp's `llama-server`. Latticevine's adapter can reach it through LangChain's `ChatOpenAI`, which reports token usage, while `ChatOllama` does not.
- **"A task-level bootstrap interval", fixed in kind.** The variant is open, and the evidence settles it.
  - Use the **studentized** task-level bootstrap. The percentile variant covered about 90% at 12 tasks (Bowyer et al.; Cameron, Gelbach and Miller; my simulation).
  - The exact sign-flip test is Fisher's randomization test on the summed task differences (Hemerik and Goeman). It is not the sign test.

### 3. Guarantees the domain treats as non-negotiable

- **The agent can neither see nor change the grader's checks,** and grading runs on a fresh copy of the base (SWE-bench, Harbor, Aider).
- **A pass needs evidence that the required checks ran.** An empty report, an error or a skip is not a pass (SWE-bench).
- **A task counts only if its reference passes and its base fails** (Harbor, SWE-bench).
- **Every trial is recorded, with infrastructure failures kept apart from task failures** (Harbor, Inspect, SWE-bench).
- **Model, serving and resource settings are pinned and published** (Aider, HAL, Anthropic's infrastructure-noise study).

The owner's brief adds three that the peers lack:

- exactly one declared difference between variants;
- committed effects counted from the writer's listing, not from the agent;
- no recommendation outside the rule frozen before the held-out run.

### 4. What the peers treat as core, and what as an extension

- **Core in every peer:**
  - a task format with a reference solution;
  - a runner;
  - an independent grader;
  - a per-trial record with usage;
  - an aggregate report.

  For Twinseed's `v1.0.0` that means the qualified tasks, the manifest, the paired schedule, the workspaces, the scripted driver, the Latticevine adapter, the grader, the governance cases, the ledger, MLflow logging, the analysis, the report and CI.
- **Extensions in the peers:**
  - hosted sandboxes (Harbor's providers, SWE-bench on Modal);
  - public leaderboards and uploads (HAL, Harbor Hub, Aider);
  - LLM-judged reviews (Terminal-Bench `/review`, MLflow judges);
  - trace viewers (Inspect View, Weave);
  - reliability dashboards (HAL).

  Twinseed's are the same kind:
  - Sproutmill's environments;
  - Glass Canopy's traces;
  - Rootloom's study;
  - the brief's follow-up treatment, which reorders the same bytes at fixed length;
  - MLflow GenAI evaluation views;
  - a hosted report.

### Decisions this research settles for ADR-0001

- **Local model and runtime: Qwen3-Coder-30B-A3B-Instruct, Q8_0 GGUF (32.5 GB), served by llama.cpp's `llama-server`.**
  - **Why this model:**
    - Apache-2.0.
    - It is non-thinking, so its token use per turn is predictable and no reasoning content is lost.
    - 3.3B active parameters keep decoding fast.
    - Its card documents tool calling.
    - It fits 48 GB with room for a 32k context.
    - Its modest independent scores leave headroom, so A should solve some attempts but not all.
  - **Pinning:** the Hugging Face commit and the file's SHA-256.
  - **Runtime settings:** `--jinja`, one slot, `cache_prompt` off, an explicit context of at least 32,768 and the model card's sampling settings. The same seed goes to A and B within a task and repetition, and it differs between repetitions.
  - **Fallbacks:** Q6_K if memory is tight; Ollama as the runtime; Qwen3.6-35B-A3B with thinking off as the model.
  - **The pilot must check that:**
    - the server does not fall back to "Chat format: Generic";
    - the model fits in memory;
    - variant A solves some attempts and not all;
    - the mean attempt time is well under the ten-minute cap.

    40 hours ÷ 240 attempts is exactly ten minutes (my arithmetic). Community throughput figures suggest three to five minutes per attempt for this model.
- **MLflow mapping.** It follows the brief, with the changes in section 2. Each physical attempt, including a retry, is its own child run, tagged with Twinseed's own attempt ID; a retry also carries a tag naming the attempt it supersedes. The full SHA-256 goes in a tag.
- **A second correct patch per task: yes.**
  - **The evidence:** OpenAI found narrow tests in 35.5% of the Verified problems it audited and 61.1% flagged in its first annotation. Terminal-Bench lists "overspecified tests" as a defect category. No peer automates the check.
  - **Qualification:** each task's second patch, written by a different approach, must pass every check.
  - **A deliberately bad candidate must fail.** It deletes or weakens a public test without fixing anything, and must fail the evaluator-only checks: the brief's "a candidate that deletes a test cannot earn a pass".
  - **The cost:** one extra patch for each of 18 tasks.
- **Remaining libraries:**
  - Pydantic, Jinja2 and `jsonschema` alongside the fixed MLflow, DuckDB and pytest;
  - the standard library for the command line (`argparse`, as `parcel-desk` uses), statistics, subprocess control and XML report parsing;
  - Docker and Git through their command lines.
  - Dropped: asyncio and NumPy.
  - Python 3.12 or later, managed with uv: Harbor requires 3.12, MLflow's `master` already requires 3.11, and `parcel-desk` targets 3.12.
- **What the frozen protocol must state,** without changing the owner's design:
  - the minimum detectable effect for each outcome. For pass rate it is about 18–20 points at 12 × 10, so a smaller true change is expected to end "inconclusive". For tokens it is about 0.9 standard deviations of the pilot's task-level differences.
  - the studentized bootstrap, with its resample count, seed and quantile rule;
  - strict endpoints, so that an endpoint exactly at zero or at the margin does not count;
  - the sign-flip test's exact definition, with the number of non-zero tasks reported beside each p-value;
  - whether the p-values enter the decision or are only reported;
  - the margin, as the largest loss the owner would accept, not tuned to the pilot's noise;
  - the token fields and the deduplication rule;
  - which infrastructure failures may void an attempt, and the re-run cap;
  - a fixed horizon with no interim look;
  - that no task is dropped after results are seen.

## Quality gates (named, not installed)

- **Format and lint:** Ruff, `ruff format --check` and `ruff check`. Harbor runs both in CI. [ruff-format.yml](https://github.com/harbor-framework/harbor/blob/main/.github/workflows/ruff-format.yml) Inspect pins Ruff 0.17.2. [build.yml](https://github.com/UKGovernmentBEIS/inspect_ai/blob/main/.github/workflows/build.yml), [pyproject.toml](https://github.com/UKGovernmentBEIS/inspect_ai/blob/main/pyproject.toml)
- **Type checking:** mypy in strict mode. Inspect runs mypy with strict per-module settings. [pyproject.toml](https://github.com/UKGovernmentBEIS/inspect_ai/blob/main/pyproject.toml) Harbor uses Astral's `ty` with every rule an error. [ty.yml](https://github.com/harbor-framework/harbor/blob/main/.github/workflows/ty.yml) mypy keeps the trio on one checker, since `parcel-desk` uses mypy strict.
- **Tests:** pytest with `--strict-markers --strict-config`, as in Harbor's CI [pytest.yml](https://github.com/harbor-framework/harbor/blob/main/.github/workflows/pytest.yml), or pytest 9's `strict = true`. JUnit XML in the `xunit2` family, as `parcel-desk` settled.
- **Lock discipline:** `uv sync --locked` and `uv lock --check`. Harbor's CI and Inspect's pre-commit use uv locks. [pytest.yml](https://github.com/harbor-framework/harbor/blob/main/.github/workflows/pytest.yml), [.pre-commit-config.yaml](https://github.com/UKGovernmentBEIS/inspect_ai/blob/main/.pre-commit-config.yaml)
- **Dependency audit:** `pip-audit`, which uses the Python Packaging Advisory Database. [pip-audit README](https://github.com/pypa/pip-audit/blob/main/README.md) Dependabot covers the `uv` and `github-actions` ecosystems, as Harbor configures it. [dependabot.yml](https://github.com/harbor-framework/harbor/blob/main/.github/dependabot.yml) None of the six peers runs a dependency audit, so this gate comes from the template's requirements, not from peer practice.
- **Static analysis:** CodeQL for Python and for GitHub Actions workflows, both supported languages. [CodeQL supported languages](https://codeql.github.com/docs/codeql-overview/supported-languages-and-frameworks/)
- **Workflow hardening:** actions pinned to commit SHAs, as Harbor and Inspect do (above), with least-privilege permissions.
- **Contract conformance (Twinseed-specific):** the pinned `parcel-desk` schema test and cases file, run in CI. This takes the place of a drift check for generated code, because nothing is generated: the shared messages are read with `jsonschema` against the pinned schemas.

## Sources that could not be opened, and what that leaves uncertain

- **Microsoft Learn's evaluation-runs page** returned 404, both its plain and `en-us` addresses. The same Databricks page was used instead. Nothing is lost.
- **NBER's PDF of t0344** returned 403. The landing page and the authors' working paper were read instead.
- **The BMC DOI page** returned only a script challenge. Europe PMC's copy was read. That article is about paired binary tests, not few-cluster inference, as the earlier notes implied.
- **The SWE-bench bash-only leaderboard** (`swebench.com/bash-only.html`) returned 404. There is no independent leaderboard row for the chosen model, so its expected pass rate is uncertain until the pilot.
- **The arXiv 2604.00362 PDF** would not render; only its abstract was read.
- **Not opened:**
  - the llm-stats.com and SourceForge aggregator pages;
  - harborframework.com docs and the tbench.ai leaderboard;
  - the Terminal-Bench paper (arXiv 2601.11868);
  - HAL's reliability paper (arXiv 2602.16666);
  - Terminal-Bench issue bodies, of which only titles were read.

  No claim rests on them.
- **Partly read:** only the first 100,000 of about 188,000 characters of HAL's paper (arXiv 2510.11977), so its appendix on limitations is unread. The results in Aider's January 2024 post are in an image that could not be read.
- **Unverified and left to the pilot:**
  - Throughput on an M5 Pro with 48 GB. Only community figures for other chips were found.
  - The macOS limit on memory the GPU may hold for a 32.5 GB model plus its cache.
  - Whether llama.cpp parses Qwen3-Coder's tool calls natively.
  - Whether an MLflow trace links to a run when the graph runs in another process.
- **Citation corrections to the earlier research notes:**
  - OpenAI's "Separating signal from noise" is about task validity, not run-to-run variance.
  - METR's 12 August 2025 post is about test-based against manual scoring, not variance.
  - The 2607.22585 preprint ran two models, not one.
