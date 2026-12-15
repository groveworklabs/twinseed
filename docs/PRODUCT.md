# Twinseed — Product Specification

Twinseed is a paired evaluation lab for changes to a coding-agent harness. It runs two versions of a harness that differ in one declared behaviour on the same maintenance tasks, grades every patch independently in a clean environment, and reports pass rate and cost side by side, so that a harness engineer can see which tasks improved, which regressed, and whether the evidence supports adopting the change.

## Problem

From the owner's brief:

- A team edits its agent instructions, adds a tool and upgrades the model in one afternoon. The next five tasks feel faster. The team cannot tell which change helped, whether easier tasks drove the improvement, or which previously working cases now fail.
- An agent's own account is not evidence. In the flagship demonstration, a receipt preview can be written twice while every receipt assertion still passes; only the writer's own record of committed previews shows the duplicate.

The same failures appear in comparable projects. The following are drawn from the research, for the owner to confirm at Gate 1:

- **Tests reject correct fixes.** In OpenAI's SWE-bench Verified annotation, 61.1% of the samples were flagged for unit tests that may mark valid solutions as incorrect. A later audit found that 35.5% of the problems it examined had tests enforcing implementation details. [Introducing SWE-bench Verified](https://openai.com/index/introducing-swe-bench-verified/), [Why we no longer evaluate SWE-bench Verified](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/)
- **A hidden serving setting moves the score more than the change being tested.** The same open-weight model scored anywhere from 72.2% to 51.9% depending on quantisation, provider and context window. A small default context "silently discards data". [Aider: details matter with open source models](https://aider.chat/2024/11/21/quantization.html)
- **One run per task misleads.** On SWE-bench Lite, SWE-agent's six runs averaged 17.94% resolved, but 32.67% of the tasks were solved in at least one of them. [SWE-agent paper](https://arxiv.org/html/2405.15793v3) A single run's pass@1 on SWE-bench Verified moved by 2.2–6.0 points between otherwise identical runs. [On Randomness in Agentic Evals](https://arxiv.org/html/2602.07150v2)
- **Cost moves far more than pass rate, and it is counted differently by each harness.** Three harnesses differed up to about 40-fold in tokens per solved task while pass rates differed by at most 8 points. The harnesses also reported tokens from different fields under different turn limits. [The Scaffold Effect in Coding Agents](https://arxiv.org/html/2607.22585v1)
- **Infrastructure noise passes for a result.** Resource settings alone moved Terminal-Bench 2.0 by 6 points with the same model, harness and tasks. [Anthropic: infrastructure noise](https://www.anthropic.com/research/infrastructure-noise)

## Users

Each user needs one or two things from Twinseed.

- **Harness engineers** change one behaviour, such as how a failed check is reported to the agent. They need a comparison that refuses to run when two things changed, and a report that shows each task's wins and regressions under the same budget.
- **Engineering leads** decide whether a gain is worth more latency and tool calls. They need pass rate and cost side by side, with honest uncertainty, and a recommendation that says "inconclusive" when the evidence is thin.
- **Evaluation maintainers** add tasks. They need to confirm that a task fails at its base, that two different correct patches pass, and that a patch which removes a check cannot pass.
- **Trio maintainers** of Latticevine and Briarhedge need the six governance cases to fail a duplicate or unapproved effect whatever the patch score. The cases run against local doubles on every change and against the real adapters before any shared schema is frozen.
- **Readers of a published result,** including people reviewing the portfolio, need to follow a failed attempt from MLflow to its tool events, decision and receipt. They also need to rebuild the report from the archived records with no model and no network.

## Product model and scope

Twinseed is open source under the MIT license. It is published from its GitHub repository: source, a wheel attached to each GitHub release, the task pack, the MLflow setup, the CI workflow and a sample report. There is no hosted service, package registry or paid model. Everything runs on one machine. The live study needs a local model on the owner's Mac.

`v1.0.0` includes:

- **The task pack.** Six development tasks and twelve held-out tasks against a pinned tag of `parcel-desk`'s application. Each task has:
  - a visible request;
  - a start patch;
  - public tests;
  - evaluator-only checks;
  - a reference patch and a second, differently written correct patch;
  - a one-step plan naming the public test command for Latticevine.

  The six development tasks cover a timezone boundary, a duplicate collection request, an empty queue, a rounding rule, a return-window cutoff and a missing receipt field.
- **Task qualification.** It proves each task before any attempt is scored.
- **The experiment manifest and the frozen protocol.** The manifest declares the one difference between A and B and every pinned input. The protocol fixes, before the held-out run, the outcomes, the repetitions, the margin and the analysis.
- **The runner.**
  - A paired, order-balanced schedule.
  - A fresh workspace per attempt.
  - Three modes, each tagged on every run it produces:
    - **scripted:** canned attempts that test the evaluator;
    - **recorded:** archived attempts re-graded and re-analysed from their stored patches and events, without the agent, to test the grader and the analysis on real agent output. The brief does not define this word, so this reading is the owner's to confirm;
    - **live:** Latticevine's workflow at a pinned revision, on a local model. Only live runs measure an agent.
- **The independent grader.**
- **The six governance cases:** a lost preview response, a rejection, a changed patch, an expired approval, an interrupted check and an ordinary successful preview. They run against local doubles, one of which writes a duplicate on purpose, and against the real Latticevine and Briarhedge adapters.
- **The ledger and MLflow tracking.**
  - The ledger is an append-only JSON Lines event log, with patch bundles and grader reports. Every attempt writes a started event and a finished event, so a crash part-way through a long study loses one attempt, not the study.
  - MLflow is logged from the ledger in a step that can be rerun.
  - A downloadable export carries stable IDs.
  - The sanitised ledger and the export are published together as the study's archive.
- **The analysis and the report.**
  - Per-task paired differences, with a task-level bootstrap interval and an exact sign-flip test for pass rate and for tokens per attempt.
  - First-attempt success, tool calls, tokens per solved task, elapsed time and an estimated cost beside them. The cost is priced from the dated pricing table in `parcel-desk`, with the table's version recorded; unknown usage is shown as unavailable.
  - A denominator audit.
  - A static HTML report.
- **CI.** The scripted suite, task qualification, the recorded runs and the six governance cases on doubles run on every change. A release check rebuilds the report from the archived export and compares it with an independent tally from the ledger.
- **The held-out study.** Ten repetitions per variant on the twelve held-out tasks, 240 attempts, at the count the pilot fixes. It runs on a pinned Latticevine release. Its archived results and report are published.

The road to `v1.0.0` follows the flagship build guide:

1. **First version, standalone.** It runs on the pinned shared application, with its six cases on doubles.
2. **The real path.** Once Latticevine's loop and the first real path through Briarhedge's gateway exist:
   - the six cases run against the real adapters;
   - the Latticevine adapter is built;
   - the pilot on the six development tasks fixes the repetitions and the margins.
3. **Release last in the trio.** The held-out study runs on a pinned Latticevine release.

After `v1.0.0`, each of these is a minor release:

- Sproutmill's environment message and provider;
- Glass Canopy's trace link;
- Rootloom's paired comparisons;
- the brief's follow-up treatment, which reorders the same failed-check bytes at a fixed length;
- new held-out tasks for later studies.

## Guarantees

These six hold for every comparison Twinseed reports. Each has a check in this repository's CI or a step the release checklist requires.

1. **Exactly one declared difference.**
   - A comparison runs only when the resolved configurations of A and B differ in exactly the one field its manifest declares. Every model budget is identical on both sides: context window, maximum output tokens, sampling settings and caps. Every pinned input must match its recorded digest.
   - A live attempt whose record does not report what ran, or reports a different Latticevine revision, failed-check setting or model than its variant declares, is rejected, not scored.
2. **Only qualified tasks are scored.** A task enters a comparison only when, through the same grader:
   - its base fails its intended check with a test failure;
   - its reference patch and its second correct patch pass every check;
   - a candidate that deletes or weakens a public test fails;
   - a candidate that adds a `conftest.py` or pytest plugin to rewrite outcomes fails.

   Qualification is recorded with the grader image's digest. It runs again whenever the task, the grader image or the pinned base changes, and it opens every study on the machine that runs it.
3. **The grader is independent of the agent.**
   - Every verdict comes from applying the candidate patch to a fresh copy of the pinned base, outside the agent's workspace, and running checks the agent never saw.
   - The checks run with their own pytest configuration. No configuration, `conftest.py` or plugin that the candidate added is loaded.
   - A pass needs a parsed report in which every required case ran and passed, and that report must agree with the exit status.
   - A missing, empty, errored or skipped required case is never a pass.
   - A fault in the grader is recorded as a grader failure, not as the agent's failure. The stored patch is then re-graded; the agent does not run again.
4. **Effects are counted from committed state.**
   - A governance case counts committed previews from the writer's preview listing, never from the agent's response.
   - Required evidence must precede approval, every preview must match its approved patch, and a retried operation must produce one committed result. Any valid order of the agent's actions is accepted.
   - A duplicate preview or an unapproved effect fails the case, whatever the patch score.
5. **Every attempt is accounted for, and the report rebuilds offline.**
   - Every physical attempt appears in the ledger, with a started and a finished event, its stop reason and its verdict. Each scheduled slot has exactly one scored attempt.
   - Timeouts and exhausted budgets are failures, and their tokens count.
   - An infrastructure failure, including an attempt that started and never finished, is retried once, and both records are kept.
   - The report is rebuilt from the archived MLflow export with no model, network or tracking server.
   - An independent tally from the ledger agrees with it on every scored attempt, and the published totals reconcile with both.
6. **No recommendation outside the frozen protocol.**
   - The held-out comparison runs only under a protocol that was committed and pushed before its first attempt. The study's first ledger event carries the protocol's digest and commit, and the scheduler refuses to start without them.
   - B is recommended only by that protocol's rule.
   - Anything else is reported as inconclusive, with the reason, including an incomplete pair.

## Architecture and data model

Twinseed is one Python package with a command line. It drives the agent and the grader as separate processes and containers, and treats its own ledger as the record of truth.

```mermaid
flowchart LR
    Tasks["Task pack<br>+ pinned parcel-desk tag"] --> Qual["Qualifier"]
    Manifest["Manifest + frozen protocol"] --> Sched["Paired schedule"]
    Qual --> Sched
    Sched --> WS["Fresh workspace<br>(export of app/ + start patch)"]
    WS --> Driver{"Driver"}
    Driver -- scripted --> Rec["Attempt record + patch"]
    Driver -- live --> LV["Latticevine adapter →<br>Latticevine workflow →<br>local model"]
    LV --> Rec
    Rec --> Grader["Grader<br>(fresh container, clean base,<br>evaluator-only checks)"]
    Cases["Governance cases"] --> Writers["Doubles, or real<br>Latticevine + Briarhedge"]
    Writers --> Listing["Preview listing<br>+ governance case"]
    Grader --> Ledger[("Ledger<br>JSON Lines + patch bundles")]
    Listing --> Ledger
    Ledger --> MLflow[("MLflow<br>SQLite + artifacts")]
    MLflow --> Export["Export with stable IDs"]
    Export --> Analysis["DuckDB analysis"]
    Analysis --> Report["Static HTML report"]
    Ledger --> Tally["Independent tally"]
    Tally -. "must agree" .-> Report
```

- **The task pack** holds each task's files and a hashed task manifest. Task files stay in Twinseed. Only the application comes from `parcel-desk`.
- **The workspace builder** exports `app/` from Twinseed's own clone of the pinned tag, outside the agent's reach, and applies the task's start patch. It commits the result as the base of a new Git repository, so the candidate patch is a diff. Commands that run the agent's code run in a per-attempt container with no network and its own caches.
- **The drivers** produce one attempt record and one patch per attempt.
  - The Latticevine adapter starts Latticevine's workflow at the pinned revision. It passes the task's one-step plan, the budgets, the seed and the failed-check setting for the variant.
  - Latticevine enforces the tool-call and time caps and returns its attempt record, including when a cap is hit.
  - The live model is a local OpenAI-compatible endpoint.
- **The grader** builds a fresh container from the clean base.
  - It applies the candidate patch and copies in the evaluator-only checks after the patch.
  - It runs them with their own pytest configuration and reads their JUnit XML reports in pytest's `xunit2` family.
  - It records the patch digest, the required case IDs and the regression outcomes.
- **The governance case runner** drives the six cases and reads the writer's preview listing and Briarhedge's governance case. It joins them to the attempt's tool events by operation ID.
- **The ledger** is an append-only JSON Lines log per study, with compressed patch bundles and grader reports. It is the record of truth: MLflow is logged from it, the export from MLflow, and an independent tally reads it directly.
- **The analysis** uses DuckDB over the export to build pairs and per-task differences. It applies the frozen protocol's statistics and adoption rule.
- **The report** is one static HTML file with per-task drill-down and links to the raw evidence.

### Entities

- **Task:** an ID, a split (development or held-out) and a version. It records the digests of every file it holds and the pinned `parcel-desk` tag and commit.
- **Study:** one MLflow experiment. The pilot and the held-out study are separate studies.
- **Comparison:** one MLflow parent run.
  - It carries the manifest digest, the declared difference and both variants' configurations.
  - On the held-out study, it also carries the protocol digest.
  - The analysis writes its verdict back to it.
- **Pair:** one task and one repetition, with an A slot and a B slot in a balanced order.
- **Slot:** one scheduled task, variant and repetition. It has one scored attempt.
- **Attempt:** one physical try at a slot, logged as one MLflow child run. It records:
  - Twinseed's run ID, the stable key, kept apart from MLflow's own run IDs;
  - the variant and the mode;
  - the stop reason;
  - input and output tokens;
  - elapsed time and tool calls;
  - the patch digest and the prompt digest.

  A retry is a new attempt that names the one it supersedes. Only the designated attempt for each slot is scored.
- **Verdict:** pass, fail or grader failure, with the required case IDs and the regression outcomes.
- **Governance case run:** a case, its operation ID and its verdict, logged as an MLflow child run with its tool events, preview listing and governance case. A failed case can be followed from tool request to decision to receipt.

### Shared messages

Three messages cross a project boundary. Twinseed decides their shapes, and each is recorded with its schema and examples in `parcel-desk`. This repository refers to them by name and validates them against the pinned schemas; it does not define their fields.

- the **attempt record** (`attempt_record/v1`), which Latticevine emits;
- the **preview listing** (`preview_listing/v1`), which the preview writer publishes;
- the **governance case** (`governance_case/v1`), which Briarhedge exports.

Later, Sproutmill's environment message joins them. Every verdict stays Twinseed's own, and none of these messages carries it.

## Non-goals for `v1.0.0`

- **Ranking model providers,** or claiming that one fixture suite represents all of software engineering.
- **Scoring by a model's confidence, the number of passing agent-written tests, or an LLM judge.** The verdict comes from maintainer-owned checks.
- **Needing a paid model** to inspect the evaluator, verify scoring or reproduce the sample report.
- **An agent loop of its own.** Twinseed drives Latticevine's workflow through an adapter and keeps a scripted driver.
- **Defining the shape of a shared message here.** Shapes are recorded in `parcel-desk`.
- **A copy of Parcel Desk's application.** Twinseed pins a tag of it and builds each task's start from the export.
- **Running other benchmarks,** such as SWE-bench or Terminal-Bench. The tasks are Twinseed's own.
- **Running attempts in parallel in the live study.** It is serial by design, on one local model.
- **A hosted service, tracking server or web interface.** MLflow runs from a local SQLite file, and the report is a static file.
- **Claiming more than the design shows:**
  - that a passing patch is mergeable code;
  - that two variants are equivalent;
  - that a token saving is a dollar saving;
  - that a result holds beyond these tasks and settings.
- **Publishing private repository content or model reasoning.**
- **The Sproutmill, Glass Canopy and Rootloom hooks.** They follow the trio's `v1.0.0` as minor releases.
