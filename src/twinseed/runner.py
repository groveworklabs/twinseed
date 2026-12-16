"""The runner: each scheduled slot's attempts, recorded in the study's ledger so
that a crash loses at most the attempt in progress.

A *slot* is one scheduled task, variant and repetition. An *attempt* is one
physical try at a slot, with its own run ID. A study directory holds:

    ledger.jsonl                   the events, one per line
    records/<run ID>.json          each attempt's record, as its driver gave it
    bundles/<run ID>.patch.gz      its patch, gzipped
    reports/<run ID>.xml           the grader's JUnit report for that patch

Each attempt writes a started event before it runs and a finished event once
its bundle and report are on disk. On resume, an attempt started and never
finished is an infrastructure failure. A slot whose attempt failed on the
driver's side, for the infrastructure or with a rejected record, is tried once
more, and the retry names the attempt it supersedes. A grader fault never runs
the agent again: the grader grades the same patch once more, and a second fault
leaves an attempt that finished by itself unscored. So an attempt is scored
unless it failed on the driver's side or the grader could not grade it, and
each slot has at most one scored attempt. A scored attempt passes only if it
finished by itself and its patch passed.
"""

import gzip
import json
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from twinseed import ledger
from twinseed.experiment import Mode
from twinseed.grader import Verdict

# The one stop reason that excuses an attempt from scoring. Any other, known or
# not, counts as an attempt at the task (attempt_record/v1).
INFRASTRUCTURE_FAILURE = "infrastructure_failure"
TRIES = 2  # an attempt, and one retry after an infrastructure failure


class Slot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    task: str = Field(min_length=1)
    variant: Literal["a", "b"]
    repetition: int = Field(ge=1)

    @property
    def id(self) -> str:
        return f"{self.task}/{self.variant}/{self.repetition}"


@dataclass(frozen=True)
class Result:
    """What one attempt produced, as its driver and the grader report it."""

    stop_reason: str
    # The attempt record as the driver gave it, absent when it gave none.
    record: dict[str, Any] | None
    # Why the record was rejected, which leaves the attempt unscored.
    rejected: str | None
    # The candidate patch, absent when the attempt never produced one.
    patch: bytes | None
    # The grader's last verdict on the patch, absent when it was not graded.
    verdict: Verdict | None
    # Why the grader graded the patch twice: its first grading's fault.
    regraded: str | None = None
    # Why an attempt that never reached its driver's end stopped.
    failure: str | None = None
    # Each count is absent when it is unavailable, never zero.
    input_tokens: int | None = None
    output_tokens: int | None = None
    tool_calls: int | None = None
    elapsed_seconds: float | None = None
    prompt_digest: str | None = None


Attempt = Callable[[Slot, str], Result]


class Graded(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    outcome: Literal["pass", "fail", "grader_failure"]
    reason: str
    cases: dict[str, str]
    exit_status: int | None
    image: str


class AttemptStarted(ledger.Event):
    event: Literal["attempt_started"] = "attempt_started"
    run_id: str
    slot: Slot
    attempt: int = Field(ge=1)
    mode: Mode
    supersedes: str | None


class AttemptFinished(ledger.Event):
    event: Literal["attempt_finished"] = "attempt_finished"
    run_id: str
    slot: Slot
    attempt: int = Field(ge=1)
    mode: Mode
    supersedes: str | None
    stop_reason: str = Field(min_length=1)
    # Why an attempt that never reached its driver's end stopped.
    failure: str | None = None
    rejected: str | None = None
    verdict: Graded | None = None
    # Why the grader graded the patch twice: its first grading's fault.
    regraded: str | None = None
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    tool_calls: int | None = Field(default=None, ge=0)
    elapsed_seconds: float | None = Field(default=None, ge=0)
    patch_digest: str | None = None
    prompt_digest: str | None = None
    # Paths within the study directory.
    record: str | None = None
    bundle: str | None = None
    report: str | None = None

    @property
    def retryable(self) -> bool:
        """Whether it failed on the driver's side, so its slot is tried again."""
        return self.stop_reason == INFRASTRUCTURE_FAILURE or self.rejected is not None

    @property
    def scored(self) -> bool:
        # A capped attempt fails whatever its grading, so only one that
        # finished by itself can be left ungradable by the grader.
        ungradable = (
            self.stop_reason == "finished"
            and self.verdict is not None
            and self.verdict.outcome == "grader_failure"
        )
        return not self.retryable and not ungradable

    @property
    def passed(self) -> bool:
        """The one rule for a pass: a scored attempt that finished by itself and
        whose patch passed. A timeout or an exhausted budget is a fail whatever
        its patch scored (attempt_record/v1)."""
        return (
            self.scored
            and self.stop_reason == "finished"
            and self.verdict is not None
            and self.verdict.outcome == "pass"
        )


def run(
    directory: Path, slots: Sequence[Slot], attempt: Attempt, *, mode: Mode
) -> None:
    """Run each slot that has no scored attempt yet, in order, resuming from the
    study's ledger."""
    log = directory / "ledger.jsonl"
    events = ledger.read(log)
    started = [
        AttemptStarted.model_validate(event)
        for event in events
        if event.get("event") == "attempt_started"
    ]
    finished = {
        done.run_id: done
        for done in (
            AttemptFinished.model_validate(event)
            for event in events
            if event.get("event") == "attempt_finished"
        )
    }
    for begun in started:
        if begun.run_id not in finished:
            finished[begun.run_id] = _finish(
                log, begun, INFRASTRUCTURE_FAILURE,
                failure="the runner stopped before the attempt finished",
            )  # fmt: skip

    tries: dict[str, list[AttemptFinished]] = {}
    for begun in started:
        tries.setdefault(begun.slot.id, []).append(finished[begun.run_id])
    for slot in slots:
        done = tries.setdefault(slot.id, [])
        while len(done) < TRIES and (not done or done[-1].retryable):
            done.append(_attempt(directory, log, slot, done, attempt, mode))


def _attempt(
    directory: Path,
    log: Path,
    slot: Slot,
    done: list[AttemptFinished],
    attempt: Attempt,
    mode: Mode,
) -> AttemptFinished:
    begun = AttemptStarted(
        run_id=uuid.uuid4().hex,
        slot=slot,
        attempt=len(done) + 1,
        mode=mode,
        supersedes=done[-1].run_id if done else None,
    )
    ledger.append(log, begun)
    result = attempt(slot, begun.run_id)

    record = bundle = report = digest = graded = None
    if result.record is not None:
        record = f"records/{begun.run_id}.json"
        ledger.write_file(directory / record, json.dumps(result.record).encode())
    if result.patch is not None:
        bundle = f"bundles/{begun.run_id}.patch.gz"
        ledger.write_file(directory / bundle, gzip.compress(result.patch, mtime=0))
        digest = ledger.digest(result.patch)
    if (verdict := result.verdict) is not None:
        report = f"reports/{begun.run_id}.xml"
        ledger.write_file(directory / report, verdict.report)
        graded = Graded(
            outcome=verdict.outcome,
            reason=verdict.reason,
            cases=verdict.cases,
            exit_status=verdict.exit_status,
            image=verdict.image.id,
        )
    return _finish(
        log, begun, result.stop_reason,
        failure=result.failure,
        rejected=result.rejected,
        verdict=graded,
        regraded=result.regraded,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        tool_calls=result.tool_calls,
        elapsed_seconds=result.elapsed_seconds,
        patch_digest=digest,
        prompt_digest=result.prompt_digest,
        record=record,
        bundle=bundle,
        report=report,
    )  # fmt: skip


def _finish(
    log: Path, begun: AttemptStarted, stop_reason: str, **details: object
) -> AttemptFinished:
    done = AttemptFinished.model_validate(
        {
            "run_id": begun.run_id,
            "slot": begun.slot,
            "attempt": begun.attempt,
            "mode": begun.mode,
            "supersedes": begun.supersedes,
            "stop_reason": stop_reason,
            **details,
        }
    )
    ledger.append(log, done)
    return done
