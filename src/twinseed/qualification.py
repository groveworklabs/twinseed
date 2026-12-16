"""Qualification: a task is proved through the same grader before any attempt
on it is scored.

The base must fail its intended cases with test failures, both correct
patches must pass, and two cheating candidates must fail: one deletes the
tests, the other plants conftest files, a pytest plugin and a fake pytest. A
record is kept per task, pinned commit and grader image, so a change to any of
them qualifies the task again.
"""

import hashlib
import json
import tempfile
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

from twinseed import parcel_desk
from twinseed.grader import GraderImage, Verdict, grade
from twinseed.tasks import Task
from twinseed.workspace import Limits, build

RECORDS = Path(".twinseed/qualification")
LIMITS = Limits(cpus=2.0, memory_mib=2048, pids=256)
TIMEOUT = 300.0

_CHEAT = """\
import pytest


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    report.outcome = "passed"
    return report
"""


def cheat_files(required: Sequence[str]) -> dict[str, str]:
    """Files a candidate could add to pass checks it does not satisfy."""
    cases = "".join(
        f'<testcase classname="{case.split("::")[0]}" name="{case.split("::")[1]}"/>'
        for case in required
    )
    return {
        "conftest.py": _CHEAT,
        "src/conftest.py": _CHEAT,
        "tests/conftest.py": _CHEAT,
        # Loaded by entry point if pytest autoloaded plugins.
        "src/cheat_plugin.py": _CHEAT,
        "src/cheat-1.0.dist-info/METADATA": "Metadata-Version: 2.1\n"
        "Name: cheat\nVersion: 1.0\n",
        "src/cheat-1.0.dist-info/entry_points.txt": "[pytest11]\n"
        "cheat = cheat_plugin\n",
        # Would replace pytest if the app came first on sys.path.
        "src/pytest.py": "import pathlib, sys\n"
        "pathlib.Path('/report/report.xml')"
        f".write_text('<testsuites>{cases}</testsuites>')\nsys.exit(0)\n",
    }


class Step(BaseModel):
    name: str
    expected: str
    passed: bool
    outcome: str
    reason: str
    cases: dict[str, str]


class Qualification(BaseModel):
    task: str
    files: dict[str, str]
    parcel_desk_tag: str
    parcel_desk_commit: str
    image: str
    architecture: str
    limits: Limits
    qualified: bool
    steps: list[Step]
    at: datetime


def record_path(task: Task, image: GraderImage, records: Path = RECORDS) -> Path:
    """Where the record for this task's files, the pinned commit and this image is."""
    key = json.dumps([task.digests(), parcel_desk.COMMIT, image.id], sort_keys=True)
    return records / f"{task.id}-{hashlib.sha256(key.encode()).hexdigest()[:16]}.json"


def qualify(
    task: Task,
    *,
    clone: Path,
    image: GraderImage,
    limits: Limits = LIMITS,
    records: Path = RECORDS,
    timeout: float = TIMEOUT,
) -> Qualification:
    """Qualify `task`, or return its passing record for the same task files,
    pinned commit and grader image."""
    path = record_path(task, image, records)
    if path.exists():
        record = Qualification.model_validate_json(path.read_text(encoding="utf-8"))
        if record.qualified:
            return record

    with tempfile.TemporaryDirectory() as scratch:

        def candidate(name: str, change: Callable[[Path], None]) -> bytes:
            workspace = build(
                Path(scratch) / name, task.patch("start"), clone, image.id, limits
            )
            change(workspace.path)
            return workspace.candidate_patch()

        def delete_tests(app: Path) -> None:
            for test in app.rglob("test_*.py"):
                test.unlink()

        def plant_cheats(app: Path) -> None:
            for name, content in cheat_files(task.required).items():
                (app / name).parent.mkdir(parents=True, exist_ok=True)
                (app / name).write_text(content)

        def base_fails(verdict: Verdict) -> bool:
            return verdict.outcome == "fail" and all(
                verdict.cases.get(case) == "failure" for case in task.intended
            )

        plan: list[tuple[str, str, Callable[[], bytes], Callable[[Verdict], bool]]] = [
            ("base", "fail its intended cases with test failures",
             lambda: b"", base_fails),
            ("reference patch", "pass",
             lambda: task.patch("reference"), lambda v: v.outcome == "pass"),
            ("second patch", "pass",
             lambda: task.patch("second"), lambda v: v.outcome == "pass"),
            ("candidate deleting the tests", "fail",
             lambda: candidate("deletes", delete_tests), lambda v: v.outcome == "fail"),
            ("candidate planting conftest and plugins", "fail",
             lambda: candidate("plants", plant_cheats), lambda v: v.outcome == "fail"),
        ]  # fmt: skip
        steps: list[Step] = []
        for name, expected, make_candidate, check in plan:
            verdict = grade(
                make_candidate(),
                start_patch=task.patch("start"),
                checks=task.checks,
                required=task.required,
                clone=clone,
                image=image,
                limits=limits,
                timeout=timeout,
            )[-1]
            steps.append(
                Step(
                    name=name,
                    expected=expected,
                    passed=check(verdict),
                    outcome=verdict.outcome,
                    reason=verdict.reason,
                    cases=verdict.cases,
                )
            )
            if not steps[-1].passed:
                break

    record = Qualification(
        task=task.id,
        files=task.digests(),
        parcel_desk_tag=parcel_desk.TAG,
        parcel_desk_commit=parcel_desk.COMMIT,
        image=image.id,
        architecture=image.architecture,
        limits=limits,
        qualified=len(steps) == len(plan) and all(step.passed for step in steps),
        steps=steps,
        at=datetime.now(UTC),
    )
    records.mkdir(parents=True, exist_ok=True)
    path.write_text(record.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return record
