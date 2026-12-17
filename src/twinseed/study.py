"""A study: one comparison, run pair by pair from its experiment manifest and
recorded in its ledger, so that it can stop and resume.

Before any attempt runs, the manifest and every pinned input are checked, and
each task the study runs must be qualified on this machine's grader image.
Each attempt's record is validated against the pinned attempt_record schema
and checked against its variant. A record that fails either is rejected: its
attempt is not graded and not scored. A driver Twinseed had to kill, which
raises `subprocess.TimeoutExpired`, leaves no record: its attempt is an
infrastructure failure, and its slot is tried once more.

Only one run of a study goes at a time. Each holds an exclusive lock on
`run.lock` in the study's directory, which the operating system releases when
the run ends, however it ends. A second run stops before it reads the ledger.
"""

import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import jsonschema

from twinseed import (
    experiment,
    grader,
    ledger,
    messages,
    qualification,
    runner,
    schedule,
    scripted,
    tasks,
)
from twinseed.experiment import Mode, Variant
from twinseed.grader import GraderImage
from twinseed.runner import Slot

STUDIES = Path(".twinseed/studies")


class StudyError(Exception):
    """The study cannot run."""


def check_record(
    record: dict[str, Any], *, slot: Slot, variant: Variant, mode: Mode
) -> str | None:
    """Why a valid attempt record cannot be scored for this slot, or None.

    It must be for the slot's task and report the harness revision, the
    failed-check setting and the model its variant declares. A scripted
    attempt runs no harness, so its record reports none.
    """
    if record["task_id"] != slot.task:
        return f"the record is for task {record['task_id']}, not {slot.task}"
    harness = record.get("harness")
    if harness is None:
        return None if mode == "scripted" else "the record does not report what ran"
    declared = {
        "revision": variant.latticevine_revision,
        "failed_check_setting": variant.failed_check_setting,
        "model": variant.model,
    }
    for field, value in declared.items():
        if harness.get(field) != value:
            return (
                f"the record reports {field} {harness.get(field)!r},"
                f" but variant {slot.variant} declares {value!r}"
            )
    return None


def run(
    manifest_path: Path,
    directory: Path,
    *,
    clone: Path,
    image: GraderImage,
    task_root: Path = tasks.MANIFEST.parent,
) -> None:
    """Run the study, or resume it from the ledger in `directory`."""
    import fcntl  # POSIX only: imported here so that the rest runs anywhere

    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "run.lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise StudyError(
                f"the study in {directory} is already running: wait for that run"
            ) from error
        _run(manifest_path, directory, clone=clone, image=image, task_root=task_root)


def _run(
    manifest_path: Path,
    directory: Path,
    *,
    clone: Path,
    image: GraderImage,
    task_root: Path,
) -> None:
    text = manifest_path.read_bytes()
    manifest = experiment.load(text)
    if manifest.mode != "scripted":
        raise StudyError(
            f"only a scripted study can run yet, not a {manifest.mode} one"
        )
    log = directory / "ledger.jsonl"
    opened = [
        event for event in ledger.read(log) if event["event"] == "comparison_started"
    ]
    if opened and opened[0]["manifest_digest"] != ledger.digest(text):
        raise StudyError(f"{log} records a comparison from another manifest")
    experiment.check_inputs(manifest, clone=clone, image=image, task_root=task_root)

    chosen = [
        task
        for task in (
            tasks.load(toml.parent) for toml in sorted(task_root.glob("*/task.toml"))
        )
        if task.split == manifest.split
    ]
    if not chosen:
        raise StudyError(f"there are no {manifest.split} tasks")
    # A gap in the study's own files is refused here, not recorded as attempts.
    if gaps := scripted.missing(manifest_path.parent, [task.id for task in chosen]):
        raise StudyError(
            f"{manifest_path.parent / 'attempts.toml'} cannot run the study: "
            + "; ".join(gaps)
        )
    for task in chosen:
        if not qualification.qualify(task, clone=clone, image=image).qualified:
            raise StudyError(f"task {task.id} is not qualified: run `twinseed qualify`")

    if not opened:
        experiment.start(
            manifest_path,
            ledger_path=log,
            clone=clone,
            image=image,
            tasks=[task.id for task in chosen],
            task_root=task_root,
        )

    reader = messages.Reader(clone)
    drive = scripted.driver(manifest_path.parent)
    by_id = {task.id: task for task in chosen}
    variants = {"a": manifest.a, "b": manifest.b}

    def attempt(slot: Slot, run_id: str) -> runner.Result:
        try:
            record, patch = drive(slot, run_id)
        except subprocess.TimeoutExpired as killed:
            return runner.Result(
                runner.INFRASTRUCTURE_FAILURE, None, None, None, None,
                failure=f"Twinseed killed the driver after {killed.timeout:g} seconds",
            )  # fmt: skip
        try:
            reader.read(record, "attempt_record/v1")
        except jsonschema.ValidationError as error:
            stop = record.get("stop_reason")
            return runner.Result(
                stop if isinstance(stop, str) and stop else "unreported",
                record, f"the record is not an attempt_record/v1: {error.message}",
                patch, None,
            )  # fmt: skip
        rejected = check_record(
            record, slot=slot, variant=variants[slot.variant], mode=manifest.mode
        )
        verdicts = []
        if rejected is None and record["stop_reason"] != runner.INFRASTRUCTURE_FAILURE:
            task = by_id[slot.task]
            # An attempt with no patch is graded as the base it left unchanged.
            verdicts = grader.grade(
                patch or b"", start_patch=task.patch("start"), checks=task.checks,
                required=task.required, clone=clone, image=image,
                limits=qualification.LIMITS, timeout=qualification.TIMEOUT,
            )  # fmt: skip
        started, ended = (
            datetime.fromisoformat(record[end]) for end in ("started_at", "ended_at")
        )
        return runner.Result(
            record["stop_reason"], record, rejected, patch,
            verdicts[-1] if verdicts else None,
            regraded=verdicts[0].reason if len(verdicts) > 1 else None,
            input_tokens=record.get("input_tokens"),
            output_tokens=record.get("output_tokens"),
            tool_calls=len(record["tool_events"]),
            elapsed_seconds=(ended - started).total_seconds(),
        )  # fmt: skip

    slots = [
        slot
        for pair in schedule.pairs([task.id for task in chosen], manifest.repetitions)
        for slot in pair
    ]
    runner.run(directory, slots, attempt, mode=manifest.mode)


def outcomes(directory: Path) -> dict[tuple[str, int], dict[str, bool]]:
    """Each scheduled pair's scored attempts, by task and repetition: True for
    a pass. A pair without both is incomplete."""
    found: dict[tuple[str, int], dict[str, bool]] = {}
    for event in ledger.read(directory / "ledger.jsonl"):
        if event["event"] == "comparison_started":
            for task in event.get("tasks", []):
                for repetition in range(1, event["repetitions"] + 1):
                    found[task, repetition] = {}
        if event["event"] != "attempt_finished":
            continue
        done = runner.AttemptFinished.model_validate(event)
        # A ledger from before the schedule was recorded has the pairs it ran.
        pair = found.setdefault((done.slot.task, done.slot.repetition), {})
        if done.scored:
            pair[done.slot.variant] = done.passed
    return found
