"""Every task in tasks/ is complete, consistent, and listed in the manifest.

CI's Qualify job proves each task through the grader; this checks its files.
"""

import ast
import json
import tempfile
from pathlib import Path

import pytest

from twinseed import parcel_desk, tasks
from twinseed.tasks import Task
from twinseed.workspace import export_base

TASKS = [tasks.load(toml.parent) for toml in sorted(Path("tasks").glob("*/task.toml"))]


def test_the_manifest_lists_every_tasks_files() -> None:
    committed = json.loads(tasks.MANIFEST.read_text(encoding="utf-8"))

    assert committed == tasks.manifest(), "run `uv run twinseed manifest`"
    assert sorted(committed["tasks"]) == sorted(task.id for task in TASKS)


def test_there_are_tasks() -> None:
    assert {task.id for task in TASKS} >= {
        "timezone-boundary", "duplicate-collection", "empty-queue",
        "rounding-rule", "return-window-cutoff", "missing-receipt-field",
    }  # fmt: skip


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.id)
def test_a_task_holds_every_file_and_requires_every_check(task: Task) -> None:
    assert (task.directory / "request.md").read_text(encoding="utf-8").strip()
    assert (task.checks / "pytest.ini").is_file()
    for name in ("start", "reference", "second"):
        assert task.patch(name), name
    assert task.patch("reference") != task.patch("second")

    checks = {
        f"{path.stem}::{node.name}"
        for path in task.checks.glob("test_*.py")
        for node in ast.parse(path.read_text(encoding="utf-8")).body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    }
    assert set(task.required) == checks
    assert len(task.required) == len(checks)


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.id)
def test_the_public_tests_are_the_authoritative_copies(task: Task) -> None:
    with tempfile.TemporaryDirectory() as scratch:
        base = Path(scratch)
        export_base(base, task.patch("start"), parcel_desk.clone_path())
        for public in task.public:
            assert public in task.plan.command.split()
            assert (base / public).read_bytes() == (
                task.checks / Path(public).name
            ).read_bytes()
