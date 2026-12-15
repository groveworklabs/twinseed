# Brief

The owner's brief for `groveworklabs/twinseed`, copied verbatim, followed by the questions asked in Stage 1 with the owner's answers, the confirmed playback and the owner's confirmation.

`README.md`, as the repository was created, begins with `<!-- scaffold:template-readme -->`: it is Scaffold's own README and not part of the brief.

## Where the brief came from

The brief is in three parts. Parts 1 and 2 are files the owner keeps outside this repository, in `/Users/fooli/Documents/Grovework Labs/`, which is not under git. Each is copied below without any change, inside a four-backtick fence so that its own headings and code fences stay as written.

1. **This repository's brief:** the whole of `portfolio-briefs/brief-twinseed.md`, dated 14 December 2026.
2. **The plan for the three flagship projects:** the whole of `flagship-build-guide.md`, dated 14 December 2026: the plan for Latticevine, Briarhedge and Twinseed, their build order and the contract between them.
3. **The owner's decisions, passed on with the task:** the message that started this first session came from another agent session, in which the owner settled on 14 December 2026 how the trio fits together. Its lists of what the owner has already decided and what is left open are copied from that message, also without change.

Read for context but not part of the brief: the Latticevine and Briarhedge briefs in the same folder, and `groveworklabs/parcel-desk`'s `docs/PRODUCT.md` and ADR-0001, which are settled.

## Part 1: `portfolio-briefs/brief-twinseed.md`

````markdown
---
name: Twinseed
portfolio: Grovework Labs
repo: https://github.com/groveworklabs/twinseed
domain: twinseed.groveworklabs.com
---

# Project brief — Twinseed, a paired evaluation lab for coding-agent changes

Grovework Labs · Flagship · MLflow, Python, DuckDB and GitHub Actions · 14 December 2026

## Summary

Twinseed compares two versions of a coding-agent harness against the same maintenance tasks. A developer changes one behavior, such as prioritizing a failing assertion when a test log exceeds the output budget. MLflow connects each attempt to its dataset, configuration, tool events and graded patch. The report shows which tasks improved, which regressed, how much work the agent performed and whether the evidence supports adopting the change.

**Problem.** A team edits its agent instructions, adds a tool and upgrades the model in one afternoon. The next five tasks feel faster. The team cannot tell which change helped, whether easier tasks drove the improvement or which previously working cases now fail. Harness changes need a repeatable evaluation method that can detect regressions as well as wins.

## Goals and non-goals

**Goals**

- Detect regressions in tool behavior and final outcomes in GitHub Actions.
- Hold the model, base repository, task, tool permissions and resource limits fixed while varying one harness behavior.
- Grade the submitted patch against maintainer-owned checks in a separate clean environment.
- Preserve failed, timed-out and inconclusive attempts in the report with enough detail to reproduce the comparison.

**Non-goals**

- Ranking model providers or claiming that one fixture suite represents all software engineering.
- Using a model’s confidence or the number of passing agent-written tests as the primary score.
- Requiring a paid model to inspect the evaluator, verify scoring or reproduce the sample report.

## Users and use cases

| User | Use case |
| --- | --- |
| Harness engineer | Compare the start of a test log with focused diagnostics under the same tool budget |
| Engineering lead | Decide whether a gain in solved tasks justifies more latency and tool calls |
| Evaluation maintainer | Add a task, confirm it fails at baseline and verify a known-good patch |

## MVP scope and trial contract

v0.1.0 ships six original Python maintenance tasks in the shared Parcel Desk application, a fictional pickup service. Include a timezone boundary, a duplicate collection request, an empty queue, a rounding rule, a return-window cutoff and a missing receipt field. Each task has a starting commit built from a pinned tag of that application, a visible request, public tests, evaluator-only acceptance tests and a reference patch. The task files stay in Twinseed. Each includes a one-step plan that names the public test command for Latticevine.

| Component | Contract | Recorded evidence |
| --- | --- | --- |
| Experiment manifest | One declared treatment difference between A and B | Resolved configuration diff and immutable input digests |
| Task qualification | Base fails the intended check and reference patch passes all checks | Baseline and reference reports |
| Attempt runner | Fresh checkout, common budget and balanced A/B execution order | Run ID, tool events, time and stop reason |
| Patch grader | Apply the candidate to a clean base with external checks | Patch digest, required case IDs and regression outcomes |
| Pair analysis | Compare A and B within each task and repetition | Both pass, only A, only B or neither |
| MLflow tracking | One experiment per study, one parent run per comparison and a child run per physical attempt | Dataset digest, variant, task, repetition, attempt number and final verdict |
| Review report | Show completion, cost and failures side by side | Per-task drill-down and links to evidence |

**Outputs.** A versioned experiment manifest, JSON Lines event log, compressed patch bundles and static HTML report. Tag every run as scripted, recorded or live. A scripted run validates the evaluator. Only live agent runs measure how an agent responds to a changed harness.

### Demo to build first

Give both harnesses the same failing pickup deadline task. Use Latticevine’s workflow at one pinned revision. The variants differ only in how it reports a failed check to the agent. Variant A returns the beginning of a noisy test log. Variant B prioritizes the failing assertion and nearby stack frames. Give both variants the same 4 KiB response limit, full-log handle and read tool. Inspect whether the agent finds the timezone error and whether the fix still handles midnight correctly.

For a hand-checkable report, feed in six scripted pairs. Two tasks pass in both variants, one passes only in A, two pass only in B and one fails in both. A solves 3/6 and B solves 4/6. Highlight the one regression beside the two wins. These illustrative outcomes test report arithmetic and provide no evidence of agent improvement.

### Flagship demonstration

Start with a scripted driver and synthetic receipts. When the companion projects are available, run the following six smoke cases against Latticevine and Briarhedge. Include a lost preview response, a rejection, a changed patch, an expired approval, an interrupted check and an ordinary successful preview. Run these six cases against local doubles in CI and against the real adapters for the integrated demo. One double writes a duplicate on purpose, so the failing case stays under test. They are separate from the six development pairs and twelve held-out maintenance tasks.

Open a failed child run in MLflow. Follow the operation ID from the LangGraph tool request to the policy decision and preview receipt. A duplicate preview or an unauthorized effect fails the case regardless of the patch score. Rebuild that verdict from the archived records with MLflow offline.

## Architecture and tech stack

```text
task pack + experiment manifest → paired trial schedule → fresh A / B workspaces
                                                                 ↓
fixed grader + clean base ← candidate patches + usage records + stop reasons
            ↓
per-attempt verdicts → per-task paired differences → adoption report
           ↓
MLflow child runs → comparison summary → GitHub Actions check
```

Freeze the treatment before running held-out tasks. For the first comparison, cap each attempt at 20 tool calls and ten minutes, with an identical model input and output budget on both sides. Run each side in a new session with independent writable state. Keep grader files out of the agent workspace and restore the authoritative test suite during grading. A patch must apply, pass required acceptance cases and preserve existing behavior. Detect missing checks and distinguish a grader failure from an unsuccessful attempt.

| Layer | Choice | Why |
| --- | --- | --- |
| Orchestration | Python, asyncio and Pydantic | Makes budgets, trial records and adapter contracts explicit |
| Execution | Local containers, Git and pytest | Rebuilds the same starting point for each trusted fixture |
| Agent adapter | Scripted driver, an adapter that drives Latticevine’s workflow and a local model command | Separates evaluator testing from measured live behavior |
| Experiment tracking | MLflow Tracking with a local SQLite backend and artifact directory | Groups related runs and exposes scores, configurations and artifacts for inspection |
| Dataset versioning | MLflow dataset inputs plus a hashed task manifest in Git | Identifies the exact task split, fixture, evaluator and reference revisions |
| Analysis | DuckDB and NumPy | Supports inspectable joins and task-level bootstrap estimates |
| Reporting | Jinja2 and embedded charts with HTML tables | Creates a portable report with links to raw evidence |

Count timeouts and exhausted budgets as unsuccessful attempts. Retry infrastructure failures once under the same configuration. If either side remains ungradable, mark the pair incomplete, show it in the denominator audit and withhold the adoption recommendation. For repeated trials, average the B-minus-A success difference within each task, then give every task equal weight. Resample tasks with their repetitions together.

### Tracking and release decisions

Log each attempt under a unique ID. Tag retries with the superseded attempt, preserve both records and score only the designated attempt for each side. Log model and graph revision, prompt digest, task version, input and output token counts, elapsed time, tool counts and verdict. Store scrubbed tool events, patch digest and grader results as artifacts. Record the pricing table version for estimated costs and show unknown usage as unavailable.

Score tool behavior with simple invariants. Check that required evidence precedes approval, every preview matches its approved patch and retries produce one committed result. Count committed results from the writer’s preview listing, never from the agent’s response. Accept alternative valid action orders. Compare both quality and resource use per solved task, including time spent on failures. Publish aggregate scores on the parent run.

In GitHub Actions, run the scripted scoring suite and six governance smoke cases on every change. Fail on broken arithmetic, missing audit links, forbidden effects or deterministic regressions. Use a separate release job for the live comparison. A noisy pilot with a wide interval should leave the adoption decision open.

## Zero-cost operations plan

- Run MLflow locally and keep one downloadable experiment export with stable IDs. The offline report reads the same sanitized records.
- Bundle the six scripted pairs, reference solutions and an offline scoring path. Keep lightweight checks in CI.
- Support a local model through a user-supplied command. Publish model identifier, quantization, runtime, configured context window, hardware and decoding settings for live results. Compute time and hardware requirements vary.
- Share original fixtures, sanitized tool events and per-task reports. Exclude private repository content and model reasoning from public artifacts.

## Milestones and roadmap to v1.0.0

Estimate 12 weeks at 8–10 hours per week for one developer.

| Target | Work | Exit evidence |
| --- | --- | --- |
| Weeks 1–2 · v0.0.1 | Qualify the six tasks and version the dataset, reference patches and grading rules | Every base fails its intended check and every reference passes |
| Weeks 3–4 · v0.1.0 | Build the paired runner, fixed grader, MLflow parent and child runs and static report | Twelve scripted attempts produce exactly 3/6 versus 4/6 in both views |
| Weeks 5–7 · v0.4.0 | Add LangGraph variants, a local agent adapter, cost accounting and tool invariants | One live pilot links a failed patch to its trajectory and experiment record |
| Weeks 8–10 · v0.7.0 | Add twelve held-out tasks, CI smoke cases and clustered intervals. Freeze the protocol | A deliberate duplicate preview fails CI even when the receipt test passes |
| Week 11 · v1.0.0-rc.1 | Run the held-out comparison, audit regressions and replay the archived export | Published totals reconcile with the attempt ledger including infrastructure retries |
| Week 12 · v1.0.0 public release | Publish licensed source, wheel, task pack, MLflow setup, CI workflow and report | A clean installation reproduces the scripted scores and rebuilds the live report from archived results |

## Success criteria and portfolio signals

**v0.1.0 is done when** the scripted scores match the hand calculation, changing two experimental factors fails validation and a candidate that deletes a test cannot earn a pass by removing the check.

**v1.0.0 release gate.** Run both variants on the six development tasks first. Use that pilot to confirm variant A solves some attempts and not all, to fix the repetition count and to state the smallest difference the study can detect for each outcome. Plan for ten repetitions per variant on 12 held-out tasks, 240 scheduled live attempts and up to 40 hours of serial agent time before retries, setup and grading. Require agreement between the MLflow export and independently rebuilt report on all scored attempts, plus six passing governance checks. Account for every attempt. Report two outcomes side by side: pass rate, and tokens per attempt over all attempts. Give each a task-level 95% bootstrap interval and an exact sign-flip test, with first-attempt success, tool calls, tokens per solved task and total elapsed time beside them. Recommend B only if all pairs are gradable, its tokens per attempt are lower with an interval that excludes zero and its pass-rate interval excludes a loss larger than the margin fixed in the protocol. An inconclusive result is a valid release outcome.

**What a hiring manager sees**

- An inspectable MLflow experiment with dataset lineage and automated tool-behavior regression checks.
- A controlled experiment that isolates a harness change and documents its trade-offs.
- An independent grader with explicit treatment of timeouts and missing evidence.
- A portfolio report that makes individual regressions as easy to inspect as the headline score.

## Risks and open questions

| Risk | Mitigation |
| --- | --- |
| A small task set produces unstable rankings | Publish individual outcomes and describe the comparison as a pilot |
| Shared caches favor the second run | Balance order, separate writable caches and record warm-up conditions |
| An agent has previously seen the fixtures | Author new held-out tasks, freeze before publication and rotate them for later experiments |

**Open question.** If focused diagnostics help, is the gain due to shorter output or better ordering? Run a follow-up treatment that reorders the same bytes while keeping length fixed.

**Implementation references** · [MLflow Tracking](https://mlflow.org/docs/latest/ml/tracking/) · [MLflow datasets](https://mlflow.org/docs/latest/ml/dataset/)
````

## Part 2: `flagship-build-guide.md`

````markdown
# Grovework Labs — Flagship build guide

Latticevine · Briarhedge · Twinseed

14 December 2026 · One developer · 8–10 hours per week

**Start with an interrupted receipt preview.** A coding agent adds a collection nickname to Parcel Desk. A reviewer approves the exact change, the preview is written and the worker dies before it receives the result. Can the next session finish without writing twice? The three projects should make the answer visible in the workflow, the approval record and the evaluation report.

| Priority | Project | Owns | First useful proof |
| --- | --- | --- | --- |
| 1 | [Latticevine](portfolio-briefs/brief-latticevine.md) | LangGraph execution, the trio’s one agent loop and Rust verification | Resume a feature with one interrupted check and no chat history |
| 2 | [Briarhedge](portfolio-briefs/brief-briarhedge.md) | Rego policy, reviewer approval and preview creation | Approve A, change to B and show that no preview was written |
| 3 | [Twinseed](portfolio-briefs/brief-twinseed.md) | Independent grading, MLflow lineage and CI checks | Detect a duplicated preview even when every receipt assertion passes |

## Build in dependency order

Each project’s first version stands alone on a pinned copy of the shared repository, so a delay in one does not block another’s first version. Two things do depend on another project: Latticevine’s gateway adapter needs Briarhedge, and Twinseed’s live study needs Latticevine’s loop. Two rules govern integration. Run one real path through the adapter and the gateway as soon as both exist. Freeze no schema until Twinseed’s six cases pass against the real adapters.

| Stage | Build | Needs | Done when |
| --- | --- | --- | --- |
| 1 | Shared repository: the Python sample application with the nickname fixture, schemas and examples for the five messages, the glossary and the seed file | Nothing | All three trio repositories pin a tag and pass the schema test |
| 2 | First versions, in any order: Latticevine v0.1.0, Briarhedge v0.1.0, and Twinseed v0.1.0 with its six cases on doubles | Stage 1 | Each standalone demo runs on the pinned shared application |
| 3 | Latticevine’s agent loop, local model adapter, failed-check setting, status command and gateway adapter. Briarhedge’s expiry, concurrency and reconciliation | Stage 2 | Each passes its own second-version exit evidence |
| 4 | One real path: adapter, gateway, checker, review, repeat call, preview and listing | Stage 3 | One approved preview flows end to end and a lost response returns the same preview ID |
| 5 | Twinseed on the real path: its six cases against the real adapters, its Latticevine adapter and the pilot on six development tasks | Stage 4 | The six cases pass and the pilot fixes repetitions and margins |
| 6 | Freeze and release in order: Briarhedge, Latticevine, then Twinseed with the held-out study on a pinned Latticevine release | Stage 5 | Each release candidate passes the six cases |
| 7 | Extensions, in any order. Each adds its hook to the trio as a minor release | Trio v1.0.0 to attach. Stage 1 alone for each standalone demo | Each attached demo runs against released trio versions |

The three roadmaps totalled 34 developer-weeks, or 35 with an integration week, before the shared repository and the single agent loop were decided. Re-estimate each roadmap when its repository is initialized. The live study also needs up to 40 hours of local inference.

## Agree on a small contract in stage 1

Keep everything shared in one repository, `groveworklabs/parcel-desk`, which depends on no project. It holds the trio’s Python sample application with the nickname fixture, versioned JSON Schemas with example files and a schema test, and a Parcel Desk glossary with one seed file. Each project pins a tag and validates the examples in its own CI. The table says which project decides each field. Five messages cross a project boundary. Briarhedge decides the checker response and the preview request with its answers. Twinseed decides the preview listing, the attempt record and the governance case. Readers ignore unknown fields and never treat an unknown value as permission. Write every digest as `sha256:<hex>`. Keep the databases private to their owners. A trace ID helps inspection. A stable operation ID controls retries. They serve different purposes.

| Field | Owner | Rule |
| --- | --- | --- |
| Task and run IDs | Twinseed or standalone driver | One task may have several independent runs |
| Thread and operation IDs | Latticevine | Resume the same thread and reuse the operation ID for a delivery retry and for the call after approval |
| Trace ID | Latticevine | Optional. One trace per attempt, for inspection only. Never use it to control a retry |
| Patch and evidence digests | Rust verifier | Recheck the actual inputs on resume. The gateway reads them from the verifier and never from the agent |
| Checker response schema | Briarhedge | Any verifier answers the gateway’s evidence question in this shape. Latticevine pins a tagged copy. An unrecognized verdict denies |
| Decision ID and policy revision | Briarhedge | Validate the reviewer’s decision against the current request |
| Preview ID and count | The preview writer in use: Briarhedge’s, or Latticevine’s bundled tool when standalone | Publish a read-only listing of operation ID, preview ID and patch digest from committed state. Twinseed reads the listing and never the agent’s response |
| Verdict and stop reason | Twinseed | Retain the underlying receipts and distinguish infrastructure failure from task failure |

## Record a three-minute walkthrough

1. **0:00–0:40** — Show the nickname diff in Latticevine and the passing verification report. Pause on a LangGraph interrupt awaiting Briarhedge’s decision.
2. **0:40–1:20** — Approve patch A, edit it before dispatch and show the stale decision with zero committed previews. Reverify B, submit it and approve it.
3. **1:20–2:10** — Lose the response after the gateway commits B. Restart the worker and show two delivery attempts, one operation ID and one preview.
4. **2:10–3:00** — Open the corresponding MLflow run. Follow the decision and receipt IDs, then show an intentionally duplicated fixture failing the independent grader. Label this walkthrough as a scripted recovery test.

Keep the six workflow checks separate from the planned 240 live coding-agent attempts. The former establish recovery and approval behavior. The latter estimate whether changing a harness lowers cost without losing task completion, on the same Latticevine workflow the checks cover.

## Extend the portfolio after the trio

Each of the three remaining projects has an independent demo and its own sample application in its own stack. Each checks its sample data against the shared seed file. Each attaches to the trio through one optional hook, added to the trio as a minor release after v1.0.0. The trio never depends on an extension. Live-model work in an extension runs on Latticevine’s loop.

- **Sproutmill** gives each Twinseed trial a clean workspace, a private database and a replayable patch. Twinseed decides a small environment message and keeps its own containers as the default. Sproutmill ships a provider command that answers in that message and a template for the shared Python application.
- **Glass Canopy** follows a failed browser assertion back to the tool call and server response in Langfuse. Its MCP server attaches to Latticevine’s loop as a tool server. Latticevine starts one trace per attempt and passes the trace context on each tool call. Glass Canopy and Twinseed read one dated pricing table from the shared repository.
- **Rootloom** supplies the starting context packet to Latticevine’s loop through a configured command. Its recall benchmark stays its own primary result. Its patch study runs in Twinseed as paired comparisons of each strategy against keyword search, graded by each task’s declared test command.
````

## Part 3: the owner's decisions, passed on with the task

````markdown
**Message shapes are decided elsewhere.** Twinseed decides three of the five shared messages, the preview listing, the attempt record and the governance case, and later the environment message for Sproutmill. They are recorded in `parcel-desk` under issue #10, which has not started; that work will draft them and ask the owner to approve them. Do not define or settle those fields in this repository's documents. Refer to the messages by name and say they live in `parcel-desk`.

**What the owner has already decided.** Present these as fixed constraints in the Stage 1 playback and do not reopen them in the research stage:

- The showcased stack: Python, MLflow for experiment tracking, DuckDB for analysis, pytest for grading and GitHub Actions for CI.
- The live study runs Latticevine's workflow at one pinned revision. Twinseed drives it through an adapter, and the two variants differ only in how it reports a failed check to the agent. Twinseed keeps a scripted driver for its own standalone checks.
- The evaluation design as the brief now states it: a pilot on the six development tasks fixes the repetition count and the margins; the plan is ten repetitions per variant on 12 held-out tasks, 240 attempts and up to 40 hours of serial agent time; pass rate and tokens per attempt are reported side by side, each with a task-level bootstrap interval and an exact sign-flip test; and the adoption rule is the one in the release gate.
- Tasks are patches against a pinned tag of `parcel-desk`'s application. The task files stay in Twinseed, and each includes a one-step plan naming the public test command for Latticevine.
- Committed results are counted from the writer's preview listing, never from the agent's response, and one double writes a duplicate on purpose.
- The six governance cases run against local doubles in Twinseed's first version, and against the real adapters before any schema in the trio is frozen. Twinseed is released last in the trio.
- Everything else in the brief and the build guide's contract table, as written.

Open, for you to settle through the playbook: which local model and inference runtime the live study uses, how attempts map onto MLflow runs (the brief proposes a parent run per comparison and a child run per attempt; MLflow's current evaluation tooling is organised differently, so check), whether each task gets a second, differently written correct patch to test the grader, the remaining libraries, and week estimates. The brief states no license, so ask the owner; mention that `parcel-desk` and `latticevine` chose MIT.

**At the roadmap stage (Stage 4).** Order the roadmap to match the build guide's dependency stages, and point out each place it departs from the brief's milestone table. In particular, the brief's v0.4.0 "LangGraph variants" are now the Latticevine adapter; the live pilot needs Latticevine's loop and the first real path through the gateway; and the held-out study runs on a pinned Latticevine release.
````

## Questions and answers

### Question 1: the license

**Asked:** The brief states no license. Which license should Twinseed use? `parcel-desk` and `latticevine` chose MIT.

**The owner's answer (15 December 2026):**

> MIT

## Confirmed playback

As presented to the owner on 15 December 2026, after question 1.

### 1. Product statement

**Twinseed** is a paired evaluation lab for changes to a coding-agent harness. A harness engineer declares the one behaviour that differs between variant A and variant B. Twinseed runs both variants on the same maintenance tasks, against a pinned copy of Parcel Desk's application, and holds the model, task, tool permissions and budgets fixed. An independent grader checks each patch in a clean environment against maintainer-owned checks. MLflow links every attempt to its dataset, configuration, tool events and graded patch. The report shows which tasks improved and which regressed, what each variant cost, and whether the evidence supports adopting B.

- **Who it is for:**
  - harness engineers comparing one change;
  - engineering leads weighing solved tasks against latency and tool calls;
  - evaluation maintainers adding and qualifying tasks.
- **Why it should exist:** a team that changes its instructions, its tools and its model in one afternoon cannot tell which change helped, whether easier tasks drove the gain, or which working cases now fail.
- **What sets it apart:**
  - It isolates one change; it does not rank models.
  - It pairs A and B within each task and repetition and analyses them at the task level. "Inconclusive" is a valid result.
  - It reports cost beside pass rate.
  - It counts committed effects from the writer's own listing, never from what the agent says.
- **In the flagship trio,** it owns independent grading, MLflow lineage and CI checks. Its first useful proof is to detect a duplicated preview even when every receipt assertion passes.

### 2. What `v1.0.0` means

Twinseed is generally available when you can observe all five of these:

1. **A clean installation reproduces the scripted scores.** The six scripted pairs give exactly 3/6 for A and 4/6 for B, in MLflow and in the report. The same installation rebuilds the live report from the archived MLflow export, offline and with no paid model.
2. **The held-out comparison has run.**
   - It used both variants of Latticevine's workflow, at a pinned Latticevine release, on 12 held-out tasks.
   - It used the repetition count that the pilot fixed. The plan is ten per variant, or 240 attempts.
   - Every attempt is accounted for, including infrastructure retries.
   - The MLflow export agrees with the independently rebuilt report on every scored attempt.
3. **The report shows pass rate and tokens per attempt side by side.** Each has a task-level 95% bootstrap interval and an exact sign-flip test. The report recommends B, or declines to, by the release gate's rule. An inconclusive result is a valid release.
4. **The six governance cases pass,** against the real Latticevine and Briarhedge adapters, and against local doubles on every change in CI. A deliberate duplicate preview fails in CI even when the receipt test passes.
5. **It is released after Briarhedge and Latticevine.** The release contains licensed source, a wheel, the task pack, the MLflow setup, the CI workflow and the report.

### 3. Constraints

**Fixed, by your decisions:**

- **The showcased stack:** Python, MLflow for experiment tracking, DuckDB for analysis, pytest for grading and GitHub Actions for CI.
- **The live study.**
  - Twinseed drives Latticevine's workflow at one pinned revision through an adapter.
  - The variants differ only in how the workflow reports a failed check. A returns the start of the log. B returns the failing assertion and nearby stack frames. Both have the same 4 KiB limit, full-log handle and read tool.
  - Twinseed keeps a scripted driver for its standalone checks.
  - Latticevine owns the trio's one agent loop.
- **The evaluation design in the brief's release gate.**
  - The pilot on the six development tasks fixes the repetition count and the margins.
  - The plan is ten repetitions per variant on 12 held-out tasks: 240 attempts and up to 40 hours of serial agent time.
  - Pass rate and tokens per attempt are reported side by side, each with a bootstrap interval and a sign-flip test.
  - Adoption follows the brief's rule.
- **Tasks are patches against a pinned tag of `parcel-desk`'s application.**
  - An agent's checkout is an export of `app/` with no git history.
  - The task files stay in Twinseed, each with a one-step plan naming the public test command.
  - Check reports are JUnit XML in pytest's `xunit2` family, as `parcel-desk` settled.
- **Committed results are counted from the writer's preview listing.** One double writes a duplicate on purpose.
- **The six governance cases run in two phases.** They run on local doubles in Twinseed's first version, and against the real adapters before any schema in the trio is frozen. Twinseed is released last in the trio.
- **Twinseed decides four messages, but they live in `parcel-desk`.** They are the preview listing, the attempt record and the governance case, and later Sproutmill's environment message. Their shapes are settled under `parcel-desk` issue #10. This repository refers to them by name and does not define their fields.
- **Everything else in the brief and the build guide's contract table, as written.** This includes:
  - one declared treatment difference;
  - per-attempt caps of 20 tool calls and ten minutes, with identical model budgets;
  - fresh workspaces with the grader's files kept out;
  - timeouts counted as failures;
  - one retry for an infrastructure failure, and no recommendation while a pair is incomplete;
  - every run tagged scripted, recorded or live;
  - no paid model needed to inspect the evaluator, verify scoring or reproduce the sample report;
  - the published model details: identifier, quantization, runtime, context window, hardware and decoding settings.

**Open, for the research and ADR-0001:**

- **The local model and inference runtime** for the pilot and the held-out study.
- **How attempts map onto MLflow runs.** The brief proposes one experiment per study, a parent run per comparison and a child run per attempt. MLflow's current evaluation tooling is organised differently, so the research checks it.
- **A second correct patch per task.** The research decides whether each task gets a second, differently written correct patch to test the grader.
- **The remaining libraries.** The brief proposes asyncio, Pydantic, local containers with Git, NumPy, and Jinja2 with embedded charts. Each is a proposal for the research to test.
- **Week estimates,** which the roadmap settles.

### 4. Distribution, license and reviewers

- **License:** open source under MIT, your answer to question 1, in the public repository `groveworklabs/twinseed`.
- **Distribution:** `v1.0.0` publishes licensed source, a wheel, the task pack, the MLflow setup, the CI workflow and the report. The wheel goes on the GitHub release (assumption A3).
- **Reviewers:** you are the only reviewer, so pull requests need no approvals (assumption A2).

### 5. Non-goals

- Ranking model providers, or claiming that one fixture suite represents all software engineering.
- Using a model's confidence, or the number of passing agent-written tests, as the primary score.
- Requiring a paid model to inspect the evaluator, verify scoring or reproduce the sample report.
- An agent loop of its own. Twinseed drives Latticevine's.
- Deciding the shape of a shared message in this repository. Those shapes live in `parcel-desk`.
- A copy of Parcel Desk's application. Twinseed pins a tag of it.
- Publishing private repository content or model reasoning.
- The Sproutmill, Glass Canopy and Rootloom hooks before the trio's `v1.0.0`. Each comes later as a minor release.

### Assumptions (mine, for you to correct)

- **A1. Hardware.** The pilot and the held-out study run on this Mac: an Apple M5 Pro with 48 GB of unified memory, on macOS 26. The local model must fit on it.
- **A2. Reviewers.** You are the only reviewer, as the build guide says one developer.
- **A3. The wheel** is attached to the GitHub release and is not published to PyPI.
- **A4. Where the live study runs.**
  - The pilot and the held-out comparison run on your machine, started by a command. They do not run on a GitHub-hosted runner, because 40 hours of local inference won't fit on one at zero cost.
  - The brief's "separate release job" in GitHub Actions checks the archived results: it rebuilds the report from the export and confirms that the totals reconcile. It does not run the agent.
  - No self-hosted runner is used, because this is a public repository.
- **A5. Held-out tasks.**
  - They are written in this public repository and frozen by digest in the protocol before the study runs.
  - The pinned model's weights are older than the tasks, so it cannot have trained on them.
  - Later studies get new held-out tasks.
- **A6. Latticevine implements, Twinseed pins and records.** Latticevine implements the failed-check setting (both variants) and the local model adapter, as its brief says. Twinseed selects, pins and records them; it does not build its own.
- **A7. The domain.** Nothing in `v1.0.0` depends on serving from `twinseed.groveworklabs.com`.
- **A8. The name.** "Twinseed" is your chosen name, not a working title.

## Confirmation

The owner's words, 15 December 2026:

> Yes, that's it
