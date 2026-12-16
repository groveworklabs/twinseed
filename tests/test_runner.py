import gzip
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from runner_child import IMAGE, SLOTS, patch

from twinseed import ledger, runner
from twinseed.grader import Verdict
from twinseed.runner import INFRASTRUCTURE_FAILURE, AttemptFinished, Result, Slot

CHILD = Path(__file__).with_name("runner_child.py")


def run_child(directory: Path, kill: str) -> int:
    return subprocess.run(
        [sys.executable, str(CHILD), str(directory), kill],
        capture_output=True, timeout=120,
    ).returncode  # fmt: skip


def attempts(directory: Path) -> list[dict[str, Any]]:
    return [
        event
        for event in ledger.read(directory / "ledger.jsonl")
        if event["event"] == "attempt_finished"
    ]


@pytest.mark.parametrize(
    "kill", ["during:two/a/1", "before-finished:one/b/1", "torn:two/b/1"]
)
def test_a_runner_killed_between_events_resumes_to_one_scored_attempt_a_slot(
    tmp_path: Path, kill: str
) -> None:
    killed = kill.partition(":")[2]

    assert run_child(tmp_path, kill) == -signal.SIGKILL
    assert run_child(tmp_path, "none") == 0

    finished = attempts(tmp_path)
    started = [
        event
        for event in ledger.read(tmp_path / "ledger.jsonl")
        if event["event"] == "attempt_started"
    ]
    assert sorted(event["run_id"] for event in started) == sorted(
        event["run_id"] for event in finished
    )
    for slot in SLOTS:
        tries = [event for event in finished if Slot(**event["slot"]) == slot]
        scored = [e for e in tries if e["stop_reason"] != INFRASTRUCTURE_FAILURE]
        assert len(scored) == 1, slot.id
        [kept] = scored
        assert gzip.decompress((tmp_path / kept["bundle"]).read_bytes()) == patch(slot)
        assert kept["run_id"] in (tmp_path / kept["report"]).read_text()
        if slot.id == killed:
            lost, retry = sorted(tries, key=lambda event: event["attempt"])
            assert lost["stop_reason"] == INFRASTRUCTURE_FAILURE
            assert lost["failure"] == "the runner stopped before the attempt finished"
            assert retry == kept
            assert (retry["attempt"], retry["supersedes"]) == (2, lost["run_id"])
        else:
            assert tries == [kept]
            assert (kept["attempt"], kept["supersedes"]) == (1, None)
        assert kept["run_id"] != slot.id

    # Resuming a finished study runs nothing more.
    before = (tmp_path / "ledger.jsonl").read_bytes()
    assert run_child(tmp_path, "none") == 0
    assert (tmp_path / "ledger.jsonl").read_bytes() == before


def test_a_finished_event_follows_its_bundle_and_report_on_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    append = ledger.append
    checked = []

    def append_checked(log: Path, event: ledger.Event) -> None:
        if isinstance(event, AttemptFinished):
            assert event.bundle is not None and event.report is not None
            assert (tmp_path / event.bundle).is_file()
            assert (tmp_path / event.report).is_file()
            checked.append(event.run_id)
        append(log, event)

    monkeypatch.setattr(ledger, "append", append_checked)
    from runner_child import main

    main(tmp_path, "none")

    assert len(checked) == len(SLOTS)


def test_an_infrastructure_failure_is_retried_once_only(tmp_path: Path) -> None:
    slot = Slot(task="one", variant="a", repetition=1)
    calls = []

    def fail(slot: Slot, run_id: str) -> Result:
        calls.append(run_id)
        return Result(INFRASTRUCTURE_FAILURE, None, None, patch=None, verdict=None)

    runner.run(tmp_path, [slot], fail, mode="scripted")
    runner.run(tmp_path, [slot], fail, mode="scripted")

    first, second = attempts(tmp_path)
    assert len(calls) == 2
    assert second["supersedes"] == first["run_id"]
    assert (first["bundle"], first["report"], first["input_tokens"]) == (
        None,
        None,
        None,
    )


def test_a_final_grader_failure_is_neither_scored_nor_tried_again(
    tmp_path: Path,
) -> None:
    slot = Slot(task="one", variant="a", repetition=1)
    calls = []

    def ungradable(slot: Slot, run_id: str) -> Result:
        calls.append(run_id)
        fault = Verdict(
            outcome="grader_failure", reason="no container", patch_digest="",
            image=IMAGE,
        )  # fmt: skip
        return Result(
            "finished", None, None, b"a patch\n", fault, regraded="no container"
        )

    runner.run(tmp_path, [slot], ungradable, mode="scripted")
    runner.run(tmp_path, [slot], ungradable, mode="scripted")

    [finished] = attempts(tmp_path)
    assert len(calls) == 1
    assert finished["verdict"]["outcome"] == "grader_failure"
    assert finished["regraded"] == "no container"
    assert not AttemptFinished.model_validate(finished).scored


@pytest.mark.parametrize("cap", ["timed_out", "tool_budget_exhausted"])
def test_a_capped_attempt_stays_a_scored_fail_when_its_grading_faults(
    cap: str,
) -> None:
    capped = AttemptFinished.model_validate(
        {
            "run_id": "capped",
            "slot": {"task": "one", "variant": "b", "repetition": 1},
            "attempt": 1,
            "mode": "scripted",
            "supersedes": None,
            "stop_reason": cap,
            "verdict": {
                "outcome": "grader_failure", "reason": "no container",
                "cases": {}, "exit_status": None, "image": IMAGE.id,
            },
        }
    )  # fmt: skip

    assert capped.scored and not capped.passed and not capped.retryable
