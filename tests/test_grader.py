"""The grader judges a candidate patch in a fresh container with checks of its own.

parcel-desk's nickname fixture stands in for a task until Twinseed has its own:
its base fails three checks and its reference patch passes them.
"""

import subprocess
import tarfile
import tomllib
from pathlib import Path

import pytest

from twinseed import grader, parcel_desk
from twinseed.grader import GraderImage, Verdict, build_image, grade, judge
from twinseed.qualification import cheat_files
from twinseed.workspace import Limits, build

CLONE = parcel_desk.clone_path()
NICKNAME = CLONE / "fixtures" / "nickname"
REQUIRED = [
    f"test_{check}_nickname::test_{check}_nickname"
    for check in ("store", "return", "show")
]
LIMITS = Limits(cpus=1.0, memory_mib=512, pids=128)


def run_grade(image: GraderImage, candidate: bytes, timeout: float = 120) -> Verdict:
    [verdict] = grade(
        candidate,
        start_patch=b"",
        checks=NICKNAME / "checks",
        required=REQUIRED,
        clone=CLONE,
        image=image,
        limits=LIMITS,
        timeout=timeout,
    )
    assert verdict.image == image
    return verdict


def patch_writing(tmp_path: Path, image: GraderImage, files: dict[str, str]) -> bytes:
    """The candidate patch of a workspace where these files were written."""
    workspace = build(tmp_path / "attempt", b"", CLONE, image.id, LIMITS)
    for name, content in files.items():
        path = workspace.path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    return workspace.candidate_patch()


def test_the_image_holds_the_apps_locked_dependencies(image: GraderImage) -> None:
    lock = tomllib.loads((CLONE / "app" / "uv.lock").read_text(encoding="utf-8"))
    locked = {p["name"]: p["version"] for p in lock["package"] if "version" in p}
    versions = subprocess.run(
        ["docker", "run", "--rm", "--network", "none", image.id, "python", "-c",
         "import importlib.metadata as m;"
         " print(m.version('pytest'), m.version('tzdata'))"],
        capture_output=True, text=True, timeout=120, check=True,
    ).stdout.split()  # fmt: skip
    host = subprocess.run(
        ["docker", "version", "--format", "{{.Server.Arch}}"],
        capture_output=True, text=True, timeout=60, check=True,
    ).stdout.strip()  # fmt: skip

    assert versions == [locked["pytest"], locked["tzdata"]]
    assert image.architecture == host
    assert image.id.startswith("sha256:")
    # Unchanged inputs keep their image, so qualification records stay valid,
    # even when it is built again from nothing, as on a fresh CI runner.
    assert build_image(CLONE) == image
    assert build_image(CLONE, cache=False) == image


def test_the_base_fails_and_the_reference_patch_passes(image: GraderImage) -> None:
    base = run_grade(image, b"")
    assert (base.outcome, base.exit_status) == ("fail", 1)
    assert base.cases == dict.fromkeys(REQUIRED, "failure")

    reference = run_grade(image, (NICKNAME / "reference.patch").read_bytes())
    assert (reference.outcome, reference.exit_status) == ("pass", 0)
    assert reference.cases == dict.fromkeys(REQUIRED, "passed")
    assert reference.patch_digest.startswith("sha256:")
    assert b"<testsuites" in reference.report


def test_a_conftest_plugin_or_fake_pytest_in_the_patch_is_not_loaded(
    tmp_path: Path, image: GraderImage
) -> None:
    candidate = patch_writing(
        tmp_path,
        image,
        cheat_files(REQUIRED),
    )

    verdict = run_grade(image, candidate)

    assert (verdict.outcome, verdict.exit_status) == ("fail", 1)
    assert verdict.cases == dict.fromkeys(REQUIRED, "failure")


def test_a_patch_that_does_not_apply_fails(image: GraderImage) -> None:
    verdict = run_grade(image, b"diff --git a/missing b/missing\nnot a patch\n")

    assert verdict.outcome == "fail"
    assert verdict.reason.startswith("the patch does not apply")


def test_checks_that_run_past_the_timeout_fail(
    tmp_path: Path, image: GraderImage
) -> None:
    init = CLONE / "app" / "src" / "parcel_desk" / "__init__.py"
    stall = init.read_text() + "import time\n\ntime.sleep(600)\n"
    candidate = patch_writing(tmp_path, image, {"src/parcel_desk/__init__.py": stall})

    verdict = run_grade(image, candidate, timeout=5)

    assert verdict.outcome == "fail"
    assert verdict.reason == "the checks ran past 5 s"


def test_a_container_fault_is_a_grader_failure_graded_once_more() -> None:
    missing = GraderImage("sha256:" + "0" * 64, "none")

    verdicts = grade(
        b"",
        start_patch=b"",
        checks=NICKNAME / "checks",
        required=REQUIRED,
        clone=CLONE,
        image=missing,
        limits=LIMITS,
        timeout=60,
    )

    assert [v.outcome for v in verdicts] == ["grader_failure", "grader_failure"]
    assert verdicts[0].patch_digest == verdicts[1].patch_digest
    assert "docker create failed" in verdicts[0].reason


@pytest.mark.parametrize(
    "error",
    [tarfile.TarError("a broken archive"), KeyError("Status"), ValueError("not JSON")],
)
def test_an_unexpected_grader_error_is_a_grader_failure_graded_once_more(
    monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    def broken(*args: object) -> None:
        raise error

    monkeypatch.setattr(grader, "export_base", broken)

    verdicts = grade(
        b"",
        start_patch=b"",
        checks=NICKNAME / "checks",
        required=REQUIRED,
        clone=CLONE,
        image=GraderImage("sha256:" + "0" * 64, "none"),
        limits=LIMITS,
        timeout=60,
    )

    assert [v.outcome for v in verdicts] == ["grader_failure", "grader_failure"]


CASE = '<testcase classname="t" name="{}"{}>'
PASSED, FAILED = CASE.format("a", "/"), CASE.format("a", "><failure/></testcase")
ERRORED, SKIPPED = (
    CASE.format("a", f"><{tag}/></testcase") for tag in ("error", "skipped")
)


@pytest.mark.parametrize(
    ("report", "exit_status", "reason"),
    [
        ("", 0, "pytest wrote no report"),
        ("<testsuites>", 0, "the report is unreadable"),
        ("<testsuites/>", 0, "the report lists no case"),
        (f"<testsuites>{CASE.format('b', '/')}</testsuites>", 0, "did not pass"),
        (f"<testsuites>{FAILED}</testsuites>", 1, "did not pass"),
        (f"<testsuites>{ERRORED}</testsuites>", 1, "did not pass"),
        (f"<testsuites>{SKIPPED}</testsuites>", 0, "did not pass"),
        (f"<testsuites>{PASSED}{FAILED}</testsuites>", 1, "did not pass"),
        (f"<testsuites>{PASSED}</testsuites>", 1, "pytest exited 1"),
    ],
    ids=["missing", "unreadable", "empty", "absent", "failed", "error", "skipped",
         "reported-twice", "exit-status-disagrees"],
)  # fmt: skip
def test_anything_short_of_evidence_is_a_fail(
    report: str, exit_status: int, reason: str
) -> None:
    outcome, why, _ = judge(report.encode(), exit_status, ["t::a"])

    assert outcome == "fail"
    assert reason in why


def test_every_required_case_passed_and_exit_zero_is_a_pass() -> None:
    report = f"<testsuites>{PASSED}{CASE.format('b', '/')}</testsuites>".encode()

    assert judge(report, 0, ["t::a", "t::b"]) == (
        "pass",
        "every required case passed",
        {"t::a": "passed", "t::b": "passed"},
    )
