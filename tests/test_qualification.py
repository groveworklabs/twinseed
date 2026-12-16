"""A task is qualified through the grader, and qualified again when it changes.

parcel-desk's nickname fixture stands in for a task until Twinseed has its own.
"""

import json
import os
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from twinseed import parcel_desk, qualification
from twinseed.grader import GraderImage
from twinseed.qualification import Qualification, qualify, record_path
from twinseed.tasks import Task, load

CLONE = parcel_desk.clone_path()
NICKNAME = CLONE / "fixtures" / "nickname"
REQUIRED = [
    f"test_{check}_nickname::test_{check}_nickname"
    for check in ("store", "return", "show")
]
BROKEN = "test_broken::test_broken"


def nickname_task(
    root: Path, *, reference: bytes | None = None, broken: bool = False
) -> Task:
    """The nickname fixture as a task. Its reference patch stands in for both
    correct patches. A broken check errors instead of failing."""
    directory = root / "nickname"
    shutil.copytree(NICKNAME / "checks", directory / "checks")
    required, intended = REQUIRED, REQUIRED
    if broken:
        (directory / "checks" / "test_broken.py").write_text(
            "import pytest\n\n\n@pytest.fixture\ndef broken():\n    raise OSError\n\n\n"
            "def test_broken(broken):\n    pass\n"
        )
        required, intended = [*REQUIRED, BROKEN], [BROKEN]
    (directory / "task.toml").write_text(
        f"""\
id = "nickname"
split = "development"
version = 1
required = {json.dumps(required)}
intended = {json.dumps(intended)}
public = ["tests/test_orders.py"]

[plan]
step = "nickname"
command = "python -m pytest tests/test_orders.py"
"""
    )
    (directory / "start.patch").write_bytes(b"")
    if reference is None:
        reference = (NICKNAME / "reference.patch").read_bytes()
    for name in ("reference", "second"):
        (directory / f"{name}.patch").write_bytes(reference)
    return load(directory)


def refuse(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("graded again")


def test_a_sound_task_qualifies_and_its_record_is_reused(
    tmp_path: Path, image: GraderImage, monkeypatch: pytest.MonkeyPatch
) -> None:
    task = nickname_task(tmp_path)
    records = tmp_path / "records"

    record = qualify(task, clone=CLONE, image=image, records=records)

    assert record.qualified, record.steps
    assert [(step.name, step.outcome) for step in record.steps] == [
        ("base", "fail"),
        ("reference patch", "pass"),
        ("second patch", "pass"),
        ("candidate deleting the tests", "fail"),
        ("candidate planting conftest and plugins", "fail"),
    ]
    assert record.steps[0].cases == dict.fromkeys(REQUIRED, "failure")
    assert record.files == task.digests()
    assert record.parcel_desk_commit == parcel_desk.COMMIT
    assert (record.image, record.architecture) == (image.id, image.architecture)
    assert record_path(task, image, records).exists()

    monkeypatch.setattr(qualification, "grade", refuse)
    assert qualify(task, clone=CLONE, image=image, records=records) == record


@pytest.mark.parametrize("change", ["task file", "grader image", "pinned commit"])
def test_any_change_qualifies_the_task_again(
    tmp_path: Path, image: GraderImage, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    task = nickname_task(tmp_path)
    records = tmp_path / "records"
    passed = Qualification(
        task=task.id, files=task.digests(), parcel_desk_tag=parcel_desk.TAG,
        parcel_desk_commit=parcel_desk.COMMIT, image=image.id,
        architecture=image.architecture, limits=qualification.LIMITS,
        qualified=True, steps=[], at=datetime.now(UTC),
    )  # fmt: skip
    path = record_path(task, image, records)
    path.parent.mkdir()
    path.write_text(passed.model_dump_json())
    monkeypatch.setattr(qualification, "grade", refuse)
    assert qualify(task, clone=CLONE, image=image, records=records) == passed

    if change == "task file":
        (task.directory / "request.md").write_text("Something new.\n")
    elif change == "grader image":
        image = GraderImage("sha256:" + "1" * 64, image.architecture)
    else:
        monkeypatch.setattr(parcel_desk, "COMMIT", "0" * 40)

    with pytest.raises(AssertionError, match="graded again"):
        qualify(task, clone=CLONE, image=image, records=records)


def test_a_base_that_errors_instead_of_failing_is_not_qualified(
    tmp_path: Path, image: GraderImage
) -> None:
    task = nickname_task(tmp_path, broken=True)

    record = qualify(task, clone=CLONE, image=image, records=tmp_path / "records")

    assert not record.qualified
    [base] = record.steps
    assert (base.name, base.passed, base.cases[BROKEN]) == ("base", False, "error")


def test_a_reference_patch_that_fixes_nothing_is_not_qualified(
    tmp_path: Path, image: GraderImage
) -> None:
    task = nickname_task(tmp_path, reference=b"")

    record = qualify(task, clone=CLONE, image=image, records=tmp_path / "records")

    assert not record.qualified
    assert [(step.name, step.passed) for step in record.steps] == [
        ("base", True),
        ("reference patch", False),
    ]


def test_the_command_reports_an_unqualified_task_and_exits_1(
    tmp_path: Path, image: GraderImage
) -> None:
    task = nickname_task(tmp_path, broken=True)

    result = subprocess.run(
        [Path(sys.executable).with_name("twinseed"), "qualify", task.directory],
        env={**os.environ, "TWINSEED_PARCEL_DESK_CLONE": str(CLONE.resolve())},
        cwd=tmp_path, capture_output=True, text=True, timeout=600,
    )  # fmt: skip

    assert result.returncode == 1, result.stderr
    assert f"Grader image {image.id} ({image.architecture})" in result.stdout
    assert "nickname: NOT qualified: base should fail its intended cases" in (
        result.stdout
    )
    assert (tmp_path / ".twinseed" / "qualification").is_dir()
