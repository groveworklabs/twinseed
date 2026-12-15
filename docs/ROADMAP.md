# `Twinseed` — Roadmap to `v1.0.0`

All work toward General Availability is tracked under the single **`v1.0.0` GitHub Milestone**, organized into **5 vertical phases** (`v0.1.0` → `v1.0.0`) using GitHub Parent Issues (`epic`) and native Sub-Issues.

Each phase ships runnable, tested, documented software rather than disconnected horizontal layers.

```mermaid
flowchart LR
    M1["v0.1.0\nScripted comparison on the pinned shop"] --> M2["v0.2.0\nUncertainty, tokens and the denominator audit"]
    M2 --> M3["v0.3.0\nLive on the real path"]
    M3 --> M4["v0.4.0\nHeld-out tasks and the frozen protocol"]
    M4 --> M5["v1.0.0\nHeld-out study and release"]
```

---

## Phase 1 — `v0.1.0`: Scripted comparison on the pinned shop

**Goal:** An evaluation maintainer qualifies the six development tasks against the pinned parcel-desk v0.1.0, a harness engineer runs twelve scripted attempts that give exactly 3/6 for A and 4/6 for B in the ledger, MLflow and the report, and the six governance cases run on local doubles in CI (build-guide stage 2; needs the parcel-desk v0.1.0 tag; estimate: 6 to 7 weeks).

### Sub-Issues
- Scaffold the repository, dev environment and CI
- Pin parcel-desk v0.1.0 and read its shared messages
- Build a fresh workspace from the pinned application
- Grade a candidate patch in a fresh container
- Qualify a task through the grader
- Write the timezone, duplicate collection and empty queue tasks
- Write the rounding, return-window and missing receipt field tasks
- Validate an experiment manifest with one declared difference
- Record attempts in a crash-safe ledger
- Run a paired, balanced schedule with the scripted driver
- Log the ledger to MLflow
- Report pair outcomes in a static HTML file
- Run the six governance cases against local doubles
- Release v0.1.0 with the scripted demo

### Exit Criteria
- On the pinned parcel-desk v0.1.0, all six development tasks qualify: each base fails its intended check with a test failure, its reference patch and second correct patch pass every check, and a test-deleting candidate and a conftest-injecting candidate both fail.
- Twelve scripted attempts give exactly 3/6 for A and 4/6 for B in the ledger, in MLflow and in the report, and the report shows the one regression beside the two wins.
- A manifest whose variants differ in two fields fails validation before any attempt runs.
- A double that writes a duplicate preview fails its governance case in CI even though the receipt test passes.
- Killing the runner part-way through the scripted study and resuming leaves every slot with exactly one scored attempt and no duplicate MLflow run.
- The parcel-desk schema test at the pinned tag passes in Twinseed's CI.

---

## Phase 2 — `v0.2.0`: Uncertainty, tokens and the denominator audit

**Goal:** An engineering lead reads pass rate and tokens per attempt side by side with task-level intervals, exact sign-flip tests and a denominator audit, applies the adoption rule from a protocol file, and rebuilds the report offline from the archive (build-guide stage 3, while Latticevine and Briarhedge build their second versions; estimate: 3 weeks).

### Sub-Issues
- Compute the studentized bootstrap and the exact sign-flip test
- Report tokens, tool calls and time for every attempt
- Retry infrastructure failures once and withhold incomplete pairs
- Apply the adoption rule from a protocol file
- Rebuild the report offline from the archive
- Release v0.2.0

### Exit Criteria
- The studentized task-level bootstrap and the exact sign-flip test give the hand-computed results on a fixed example, and the same interval on Python 3.12 and on the newest supported Python.
- Tokens per attempt counts every scored attempt, failures and timeouts included, and a missing count shows as unavailable, never zero.
- A driver-side infrastructure failure is retried once with both records kept, and a pair still ungradable makes the result inconclusive with that reason.
- Each branch of the adoption rule (recommend B, do not recommend, inconclusive) is produced by a scripted study.
- The release workflow rebuilds the report from an archive with the network off and fails when the export and the ledger tally disagree.

---

## Phase 3 — `v0.3.0`: Live on the real path

**Goal:** The six governance cases pass against the real Latticevine and Briarhedge adapters, and a live pilot drives Latticevine's workflow on the local model over the six development tasks and fixes the repetitions and the margins (build-guide stage 5; needs Latticevine's agent loop and gateway adapter, Briarhedge's expiry and reconciliation, the first real path through both, and parcel-desk v0.2.0; estimate: 3 to 4 weeks plus pilot machine time).

### Sub-Issues
- Move to parcel-desk v0.2.0 and price estimated cost
- Drive Latticevine's workflow through the adapter
- Test Latticevine's caps, seed and workspace scope with scripted attempts
- Serve and pin the local model and record its settings
- Run the six governance cases against the real adapters
- Run the live pilot on the six development tasks
- Fix the repetitions and margins from the pilot
- Re-grade archived pilot attempts as recorded runs in CI
- Release v0.3.0

### Exit Criteria
- The six governance cases pass against the real adapters at pinned revisions, and the duplicate double still fails in CI.
- One live pilot attempt that failed is followed from its MLflow child run to its tool events, patch and grader report.
- The pilot shows variant A solving some attempts and not all, and records the mean attempt time with the prompt cache off and on.
- The pilot's results fix the repetition count, the minimum detectable effects and the margin, written into a draft protocol.
- Archived pilot attempts are re-graded in CI as recorded runs and give their archived verdicts.

---

## Phase 4 — `v0.4.0`: Held-out tasks and the frozen protocol

**Goal:** An evaluation maintainer qualifies twelve held-out tasks and freezes the protocol, so that the held-out study can start on a pinned Latticevine release with nothing left to decide (between build-guide stages 5 and 6; estimate: 3 weeks).

### Sub-Issues
- Write held-out tasks 1 to 4
- Write held-out tasks 5 to 8
- Write held-out tasks 9 to 12
- Freeze the protocol and refuse to start without it
- Rehearse the held-out study with the scripted driver
- Release v0.4.0

### Exit Criteria
- All twelve held-out tasks qualify on both grader images.
- The protocol is committed and pushed, and the scheduler refuses to start a held-out study without its digest and commit.
- A scripted rehearsal of the full 240-slot schedule, interrupted and resumed, ends with every slot scored once and passes the release check.

---

## Phase 5 — `v1.0.0`: Held-out study and release

**Goal:** The held-out comparison runs on a pinned Latticevine release, its archive rebuilds offline into the published report, and Twinseed is released last in the trio (build-guide stage 6; needs Briarhedge and Latticevine released first; estimate: 2 to 3 weeks plus up to 40 hours of local inference).

### Sub-Issues
- Pin the trio's release candidates and pass the six cases
- Run the held-out comparison
- Audit regressions and reconcile the totals
- Write the installation, MLflow and task guides
- Review the security invariants before release
- Publish v1.0.0

### Exit Criteria
- The six governance cases pass against Briarhedge's and Latticevine's release candidates.
- Every one of the held-out study's scheduled slots has exactly one scored attempt, and every voided attempt is listed.
- The published report gives pass rate and tokens per attempt with intervals and sign-flip tests, states the minimum detectable effects, and gives the protocol's verdict.
- A clean installation from the wheel reproduces the scripted scores and rebuilds the live report offline from the archive.

### `v1.0.0` GA Release Checklist
- [ ] Briarhedge's and Latticevine's v1.0.0 are tagged, and Twinseed pins Latticevine's release and parcel-desk's v1.0.0 by tag and commit.
- [ ] The six governance cases pass against the real adapters at the pinned releases, and on doubles in CI.
- [ ] A clean installation from the wheel reproduces 3/6 and 4/6 and rebuilds the live report offline from the archived export.
- [ ] The release workflow passes: the export and the independent tally agree on every scored attempt.
- [ ] Every scheduled slot of the held-out study has exactly one scored attempt, and every voided attempt is listed with its tokens.
- [ ] The protocol digest in the study's first ledger event matches the committed protocol.
- [ ] The report states the minimum detectable effects and the protocol's verdict, or inconclusive with its reason.
- [ ] The model, runtime, serving settings, hardware and container limits are published with the results.
- [ ] The archive contains no model reasoning, credential or private content.
- [ ] No open issue is labelled as blocking the release.

---

## Post-`v1.0.0` Horizons (Future)
- Sproutmill's environment message and provider, giving each trial a clean workspace while Twinseed's own containers stay the default.
- Glass Canopy's trace link, using Latticevine's trace per attempt and the shared pricing table.
- Rootloom's paired comparisons of each retrieval strategy against keyword search, graded by each task's declared test command.
- The brief's follow-up treatment: reorder the same failed-check bytes at a fixed length, to tell shorter output from better ordering.
- New held-out tasks for later studies, and more tasks rather than more repetitions where power allows.
- MLflow GenAI evaluation views over stored traces, with a code scorer that reads the grader's verdict.
- Hosting the published report at twinseed.groveworklabs.com.
