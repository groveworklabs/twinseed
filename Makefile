# CI runs these same targets. `make test` needs Docker running.

# bash for pipefail in `audit`; set there, not in .SHELLFLAGS, which the
# GNU make 3.81 that macOS ships ignores.
SHELL := bash

.PHONY: setup lint format test build audit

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

test:
	uv run pytest

build:
	uv build

# pipefail, so a stale lock that stops `uv export` cannot pass as a clean audit.
audit:
	set -o pipefail; uv export --locked --all-groups --no-emit-project \
	  | uv run pip-audit --require-hashes --disable-pip --progress-spinner off -r /dev/stdin
