# Changelog

Each release names every pinned input it was built and qualified against. The ledger's event format is named here whenever it changes.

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
