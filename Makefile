# CI runs these same targets. `make test` needs Docker running.

# bash for pipefail in `audit`; set there, not in .SHELLFLAGS, which the
# GNU make 3.81 that macOS ships ignores.
SHELL := bash

.PHONY: setup lint format test build audit qualify scripted-suite governance-cases

setup:
	uv sync --locked

lint:
	uv lock --check
	uv run ruff format --check
	uv run ruff check
	uv run mypy

format:
	uv run ruff format
	uv run ruff check --fix

# Fetches Twinseed's clone of the pinned parcel-desk once and verifies it every
# time, then runs parcel-desk's schema test on that copy before Twinseed's tests.
test:
	uv run twinseed parcel-desk
	uv run python -m pytest "$$(uv run twinseed parcel-desk)/contract/tests"
	uv run pytest

build:
	uv build

# pipefail, so a stale lock that stops `uv export` cannot pass as a clean audit.
audit:
	set -o pipefail; uv export --locked --all-groups --no-emit-project \
	  | uv run pip-audit --require-hashes --disable-pip --progress-spinner off -r /dev/stdin

# Qualifies every task under tasks/ through the grader, on this machine's
# architecture. A record per task, pinned commit and grader image is kept in
# .twinseed/qualification, so an unchanged task is not graded again.
qualify:
	uv run twinseed parcel-desk
	uv run twinseed qualify

# The scripted study's twelve canned attempts through the whole evaluator,
# which must give exactly 3/6 for A and 4/6 for B in the ledger, in MLflow and
# in the report. `make test` runs it too.
scripted-suite:
	uv run twinseed parcel-desk
	uv run pytest tests/test_scripted_suite.py

# The six governance cases on local doubles: all pass on the faithful double,
# and the duplicating double fails its lost-response case although the receipt
# check passes. `make test` runs them too.
governance-cases:
	uv run twinseed parcel-desk
	uv run pytest tests/test_governance.py
