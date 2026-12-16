"""The grader: a candidate patch on a fresh copy of the clean base, judged in a
fresh container by checks the agent never saw.

A task's checks directory holds its checks and their own `pytest.ini`. Each
required case ID is `<classname>::<name>`, as pytest writes them in its JUnit
report, such as `test_store_nickname::test_store_nickname`.
"""

import functools
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
import xml.etree.ElementTree as ElementTree
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from twinseed import ledger, parcel_desk
from twinseed.workspace import Limits, export_base, git

# The base images are pinned inputs: moving either reruns qualification.
PYTHON = (
    "python:3.12-slim"
    "@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
)
UV = (
    "ghcr.io/astral-sh/uv:0.13.7"
    "@sha256:96f40d3904aad8d0bd010539001d36c8e2188b981e1334471a90c4a1d93bb490"
)
DOCKERFILE = f"""\
FROM {PYTHON}
COPY pyproject.toml uv.lock /deps/
# uv's cache and lock files hold details of the machine that built the image,
# so they go to throwaway mounts, never into a layer.
RUN --mount=from={UV},source=/uv,target=/usr/local/bin/uv \\
    --mount=type=tmpfs,target=/root/.cache --mount=type=tmpfs,target=/tmp \\
    uv export --locked --all-groups --no-emit-project --no-header \\
      --project /deps --output-file /deps/requirements.txt \\
 && uv pip install --python /usr/local/bin/python3 --system --no-deps \\
      --require-hashes --no-cache -r /deps/requirements.txt \\
 && rm -r /deps
# The application under test is mounted at /app. This puts its src after the
# standard library and site-packages, so it can never shadow pytest.
RUN echo /app/src > /usr/local/lib/python3.12/site-packages/twinseed-app.pth
"""

Outcome = Literal["pass", "fail", "grader_failure"]


@dataclass(frozen=True)
class GraderImage:
    id: str
    architecture: str


@dataclass(frozen=True)
class Verdict:
    outcome: Outcome
    reason: str
    patch_digest: str
    image: GraderImage
    # Each required case ID and its outcome in the report.
    cases: dict[str, str] = field(default_factory=dict)
    exit_status: int | None = None
    report: bytes = b""


def build_image(clone: Path, *, cache: bool = True) -> GraderImage:
    """Build the grader image for the pinned tag on this machine's architecture:
    Python 3.12 with the application's locked dependencies, dev group included.

    The build is reproducible: the same inputs give the same image ID on any
    machine of the same architecture, with or without Docker's build cache.
    """
    parcel_desk.verify(clone)
    with tempfile.TemporaryDirectory() as scratch:
        context = Path(scratch)
        archive = context / "app.tar"
        git(
            "-C", clone, "archive", "--output", archive,
            f"{parcel_desk.COMMIT}:app", "pyproject.toml", "uv.lock",
        )  # fmt: skip
        with tarfile.open(archive) as tar:
            tar.extractall(context, filter="data")
        archive.unlink()
        (context / "Dockerfile").write_text(DOCKERFILE)
        # Build times would give the same inputs a new image ID on every fresh
        # build: no provenance attestation, which records them, and every
        # timestamp in the image, its layers' files included, set to 1970.
        _docker(
            "build", "--quiet", "--provenance=false", "--iidfile", str(context / "id"),
            *([] if cache else ["--no-cache"]),
            "--build-arg", "SOURCE_DATE_EPOCH=0",
            "--output", f"type=image,name=twinseed-grader:{parcel_desk.TAG},"
            "rewrite-timestamp=true,unpack=false",
            str(context), timeout=900,
        )  # fmt: skip
        image = (context / "id").read_text().strip()
    architecture = _docker("image", "inspect", "--format", "{{.Architecture}}", image)
    return GraderImage(image, architecture.strip())


def grade(
    candidate: bytes,
    *,
    start_patch: bytes,
    checks: Path,
    required: Sequence[str],
    clone: Path,
    image: GraderImage,
    limits: Limits,
    timeout: float,
) -> list[Verdict]:
    """Grade `candidate`. A grader failure is graded once more, from the same
    stored patch. Returns every verdict; the last one stands."""
    if not required:
        raise ValueError("a task needs at least one required case")
    once = functools.partial(
        _grade_once, candidate, start_patch, checks, required, clone, image,
        limits, timeout,
    )  # fmt: skip
    verdicts = [once()]
    if verdicts[0].outcome == "grader_failure":
        verdicts.append(once())
    return verdicts


def judge(
    report: bytes, exit_status: int, required: Sequence[str]
) -> tuple[Outcome, str, dict[str, str]]:
    """A pass needs every required case present, run and passed, and pytest's
    exit status to agree. Anything else is a fail."""
    if not report:
        return "fail", "pytest wrote no report", {}
    try:
        root = ElementTree.fromstring(report)
    except ElementTree.ParseError as error:
        return "fail", f"the report is unreadable: {error}", {}
    found: dict[str, str] = {}
    for case in root.iter("testcase"):
        case_id = f"{case.get('classname')}::{case.get('name')}"
        outcome = next(
            (c.tag for c in case if c.tag in ("failure", "error", "skipped")), "passed"
        )
        # A case reported twice keeps its worse outcome.
        if found.get(case_id, "passed") == "passed":
            found[case_id] = outcome
    if not found:
        return "fail", "the report lists no case", {}
    cases = {case_id: found.get(case_id, "missing") for case_id in required}
    if any(outcome != "passed" for outcome in cases.values()):
        return "fail", "a required case did not pass", cases
    if exit_status != 0:
        return "fail", f"the cases passed but pytest exited {exit_status}", cases
    return "pass", "every required case passed", cases


def _grade_once(
    candidate: bytes,
    start_patch: bytes,
    checks: Path,
    required: Sequence[str],
    clone: Path,
    image: GraderImage,
    limits: Limits,
    timeout: float,
) -> Verdict:
    verdict = functools.partial(
        Verdict,
        patch_digest=ledger.digest(candidate),
        image=image,
    )
    try:
        parcel_desk.verify(clone)
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch).resolve()
            app, reports = root / "app", root / "report"
            app.mkdir()
            reports.mkdir()
            export_base(app, start_patch, clone)
            if candidate:
                try:
                    git("-C", app, "apply", "-", stdin=candidate)
                except RuntimeError as error:
                    return verdict("fail", f"the patch does not apply: {error}")
            # The checks arrive after the patch, in a directory of their own.
            shutil.copytree(checks, root / "checks")

            container = _docker(
                "create", "--pull", "never", "--network", "none",
                "--cpus", str(limits.cpus), "--memory", f"{limits.memory_mib}m",
                "--memory-swap", f"{limits.memory_mib}m",
                "--pids-limit", str(limits.pids),
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--user", f"{os.getuid()}:{os.getgid()}",
                "--volume", f"{app}:/app:ro",
                "--volume", f"{root / 'checks'}:/checks:ro",
                "--volume", f"{reports}:/report", "--workdir", "/report",
                "--env", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
                "--env", "PYTHONDONTWRITEBYTECODE=1", "--env", "HOME=/tmp",
                image.id,
                "python", "-P", "-m", "pytest", "-c", "/checks/pytest.ini",
                "--rootdir", "/checks", "--confcutdir", "/checks",
                "-p", "no:cacheprovider", "-o", "junit_family=xunit2",
                "--junitxml", "/report/report.xml", "/checks",
            ).strip()  # fmt: skip
            try:
                try:
                    subprocess.run(
                        ["docker", "start", "--attach", container],
                        capture_output=True, timeout=timeout,
                    )  # fmt: skip
                except subprocess.TimeoutExpired:
                    return verdict("fail", f"the checks ran past {timeout} s")
                state = json.loads(
                    _docker("inspect", "--format", "{{json .State}}", container)
                )
            finally:
                subprocess.run(
                    ["docker", "rm", "--force", container],
                    capture_output=True, timeout=60,
                )  # fmt: skip
            # Docker's own errors, never the candidate's exit status.
            if state["Status"] != "exited" or state["Error"]:
                return verdict("grader_failure", f"the container failed: {state}")
            report_file = reports / "report.xml"
            report = report_file.read_bytes() if report_file.exists() else b""
            outcome, reason, cases = judge(report, state["ExitCode"], required)
            return verdict(
                outcome,
                reason,
                cases=cases,
                exit_status=state["ExitCode"],
                report=report,
            )
    # Any fault of the grader's own, such as unreadable output from Docker, is a
    # grader failure, graded once more; it never runs the agent again.
    except (
        OSError, RuntimeError, subprocess.SubprocessError, parcel_desk.PinError,
        KeyError, ValueError, tarfile.TarError,
    ) as error:  # fmt: skip
        return verdict("grader_failure", f"{type(error).__name__}: {error}")


def _docker(*args: str, timeout: float = 120) -> str:
    result = subprocess.run(
        ["docker", *args], capture_output=True, text=True, timeout=timeout
    )
    if result.returncode != 0:
        raise RuntimeError(f"docker {args[0]} failed: {result.stderr.strip()}")
    return result.stdout
