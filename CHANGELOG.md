# Changelog

Each release names every pinned input it was built and qualified against. The ledger's event format is named here whenever it changes.

## v0.2.0

Uncertainty, tokens and the denominator audit. The scripted comparison now reports pass rate and tokens per attempt side by side. Each has a studentized task-level bootstrap interval and an exact sign-flip test. A denominator audit accounts for every scheduled slot. A protocol file's adoption rule gives the verdict, and a study's archive rebuilds the report offline. The scripted demo still gives 3 of 6 for A and 4 of 6 for B. Its protocol's verdict is inconclusive, because one attempt's token counts are unavailable.

### Pinned inputs

All are unchanged from v0.1.0: parcel-desk `v0.1.0` (commit `135e4a7249c28c22dc069b33a24c7c17b25306c6`), the task manifest `sha256:ab0a213ef8f5ba368da9a918223ec17cc759c9503a1bb5df0f92c87714c83215`, the grader image's base images, and its IDs on arm64 (`sha256:e96cd1e7…`) and amd64 (`sha256:4dab5ded…`). Latticevine and a model are still not used.

### Added

- **The statistics** (#17): `twinseed.stats`, in standard-library Python over exact fractions. Each task's B-minus-A difference is its mean over its complete pairs.
  - **The interval** is a studentized (bootstrap-t), task-level, two-sided interval:
    - resample indices are drawn only as `int(random() * n)` from a seeded generator, so every Python gives the same interval;
    - a resample whose tasks all have the same mean has t = 0 at the estimate, and is infinite otherwise.
  - **The test** is Fisher's exact sign-flip test over all 2ⁿ sign vectors, with the number of non-zero task differences beside each p-value.
  - **Endpoints are strict:** an endpoint exactly at zero or at the margin does not count.
- **Tokens, tool calls and time for every attempt** (#18). Pass rate and tokens per attempt sit side by side, each with its interval and test. First-attempt success, tool calls per attempt, tokens per solved task and total elapsed time sit beside them.
  - Tokens are each scored attempt's input plus output tokens, from its own record.
  - A pair with an unavailable count leaves the token measures, never as zero, and the report names the attempt.
- **The denominator audit** (#19). The report lists every scheduled slot and what it counted as, every voided attempt with its tokens, and every retry and re-grade.
- **The protocol and the adoption rule** (#20). `twinseed report --protocol FILE` applies the protocol's rule, writes the verdict to the comparison's parent run in MLflow, and shows it at the top of the report.
  - **The verdict is "recommend B"** only if every pair is gradable, B's tokens-per-attempt interval lies wholly below zero, and its pass-rate interval lies wholly above a loss of the margin.
  - **It is "do not recommend B"** if either interval lies wholly against B.
  - **Anything else is "inconclusive",** including a missing token count. Every verdict gives its reasons.
- **The archive and the offline rebuild** (#21):
  - `twinseed archive` writes `<study>-archive.tar.gz`.
  - `twinseed rebuild` rebuilds its report from the export alone, with no model, network, grader or tracking server, and fails unless it agrees with the archived ledger.
  - The manually started **Release check** workflow downloads a release's archives and rebuilds each with the network off.

### Changed

- **Totals and statistics count complete pairs only** (#19). A pair with a side unscored or never run is withheld and makes the result inconclusive. `twinseed run`, `twinseed report` and the report say so.
- **The check against the ledger covers every attempt** (#77). For each attempt, scored or not, it compares the pass and the input and output token counts. A stale export, or a run `twinseed log` left unfinished, is refused.
- **Retries** (#19). Only a failure on the driver's side, an infrastructure failure or a rejected record, runs the agent again, once. A driver that Twinseed kills (`subprocess.TimeoutExpired`) is an infrastructure failure with its reason recorded.

### Fixed

- **Timeouts and exhausted budgets** (#64). A timed-out or budget-exhausted attempt is a fail, whatever its patch scored, in the ledger, MLflow and the report. The UTC-time and `sha256:` digest helpers are shared.
- **Grader faults** (#19). A grader fault that survives its re-grade leaves the attempt unscored and its pair incomplete. It no longer counts as the agent's fail, and it never runs the agent again. A capped attempt stays a scored fail.
- **Second runs** (#65). A second `twinseed run` on a study that is already running stops with an error and writes nothing.
- **Task-file refusals** (#66). The refusal for task files that differ from `tasks/manifest.json` names each file, and Finder's `.DS_Store` is ignored.
- **Account details** (#78). Archive members record no account name or ID. The archive is checked exactly as it is published. An empty protocol is refused.
- **Incomplete canned attempts** (#79). A scripted study with a missing canned attempt or patch is refused before it records anything.
- **The bootstrap's order statistic** (#80) is exact at every level, for example at 0.9 and 0.8.

### Formats

- **The ledger** stays `twinseed-ledger/v1`, and v0.1.0 ledgers still read.
  - `comparison_started` gains `tasks`: the tasks it schedules, in order.
  - `attempt_finished` gains `regraded`: the first grading's fault when a patch was graded twice.
- **The export** gains `tasks` and `repetitions` on the comparison row and `regraded` on each attempt row. `verdict` is an attempt's grader verdict only.
- **The protocol** is a TOML file with:
  - `outcomes = ["pass_rate", "tokens_per_attempt"]`;
  - `repetitions`;
  - `margin`, the largest pass-rate loss as a fraction;
  - `horizon = "fixed"`;
  - `p_values = "reported"` or `"decide"`;
  - `void`, any of `infrastructure_failure`, `rejected_record` and `grader_failure`;
  - `[bootstrap]` with `resamples`, `seed`, `level` and `zero_standard_error`;
  - `[minimum_detectable_effect]` with `pass_rate` and `tokens_per_attempt`.

  `studies/scripted/protocol.toml` is the scripted study's.
- **The verdict** is written to the parent run as:
  - the tag `twinseed.adoption`;
  - the metrics `recommend_b`, `inconclusive`, and `pass_rate.*` and `tokens_per_attempt.*` (`estimate`, `low`, `high`, `p_value`, `nonzero` and `tasks`, NaN when unavailable);
  - the artifact `verdict.json`, which holds the verdict, the reasons, the protocol's digest and settings, and both outcomes.
- **The archive** is `<study>-archive.tar.gz`, holding `<study>/ledger.jsonl`, `<study>/export/export.jsonl`, `<study>/export/artifacts/<run ID>/…` and `<study>/protocol.toml`.
  - Each attempt record keeps only the fields its pinned schema defines.
  - The home directory is written as `~`.
  - Members carry no account name or ID.
  - An archive holding a credential, a reasoning field or a home-directory path is refused.

## v0.1.0

The first release: a scripted comparison on the pinned shop. With no agent and no model, twelve canned attempts run through the whole evaluator. They give exactly 3 of 6 for A and 4 of 6 for B in the ledger, in MLflow and in the report. The six governance cases run on local doubles. The README's quickstart reproduces the demo from a clean checkout.

### Pinned inputs

- **parcel-desk:** tag `v0.1.0`, commit `135e4a7249c28c22dc069b33a24c7c17b25306c6`, recorded together in `src/twinseed/parcel_desk.py`. Its schema test runs in CI against Twinseed's clone.
- **The task pack:** six development tasks. Their manifest, `tasks/manifest.json`, has the digest `sha256:ab0a213ef8f5ba368da9a918223ec17cc759c9503a1bb5df0f92c87714c83215`.
- **The grader image's base images:**
  - `python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`;
  - `ghcr.io/astral-sh/uv:0.13.7@sha256:96f40d3904aad8d0bd010539001d36c8e2188b981e1334471a90c4a1d93bb490`.
- **The grader image:** built reproducibly. Its IDs are:
  - arm64, Docker Desktop 29.10: `sha256:e96cd1e7310bff22415404e447c6df2acacab7c4ff2d598a52b25a4f469c153c`;
  - amd64, GitHub's Ubuntu runners: `sha256:4dab5ded08a5909006bf8471509c470e3960d3c83a881eb1696fbbe90853d512`.
- **Latticevine and the model:** none. This release runs no harness and no model.

### Added

- **Workspaces** (#4): built from the pinned application with the task's start patch. Each command runs in a container with no network and recorded limits. The candidate patch is read through a private Git copy, never the workspace's own `.git`.
- **The grader** (#5): grades a candidate patch in a fresh container from the clean base. The checks are copied in after the patch and run with their own pytest configuration, with plugin autoloading off. A pass needs every required case present, run and passed, in agreement with the exit status.
- **Qualification** (#6): `twinseed qualify` requires four things of each task. Its base fails its intended cases with test failures; its two correct patches pass every check; a test-deleting candidate fails; and a candidate that plants a conftest, a plugin and a fake pytest fails. The record is kept per task digest, pinned commit and grader image.
- **Six development tasks** (#7, #8): timezone boundary, duplicate collection, empty queue, rounding rule, return-window cutoff and missing receipt field. Each has a request, a start patch, a public test, evaluator-only checks, two correct patches and a one-step plan. The rounding task's amounts are whole minor units, added by its start patch, because parcel-desk `v0.1.0` has none.
- **The experiment manifest** (#9): A and B may differ only in the declared harness setting. The model, every budget and both caps must match. Every pinned input is checked against its digest before a comparison starts.
- **The ledger** (#10): append-only JSON Lines, format `twinseed-ledger/v1`. Each attempt has a started and a finished event, with its record, patch bundle and grader report on disk first. On resume, an unfinished attempt becomes an infrastructure failure and is retried once, and a half-written last line is discarded.
- **The paired schedule and the scripted driver** (#11): `twinseed run`.
  - A and B run back to back in each pair, in a balanced order.
  - The canned attempt records are validated against `attempt_record/v1`.
  - A record that does not report what its variant declares is rejected and not scored.
- **MLflow** (#12): `twinseed log` logs a study from its ledger to a local SQLite store: one experiment per study, a parent run per comparison and a child run per attempt. It can rerun with no duplicates, and completes runs a crash left unfinished.
- **The export and the report** (#13): `twinseed report` exports the study from MLflow. It builds one static HTML file from the export with DuckDB and Jinja2, and writes it only if an independent tally from the ledger agrees on every scored attempt.
- **Six governance cases on local doubles** (#14): `twinseed cases`. They are lost response, rejection, changed patch, expired approval, interrupted check and ordinary success, judged from the writer's preview listing and never from the agent. The duplicating double fails its lost-response case although the receipt check passes.
- **CI:** lint, tests on Python 3.12 and 3.15, build, audit, qualification on amd64, the scripted suite and the governance cases. All are required by the `Protect main` ruleset.
