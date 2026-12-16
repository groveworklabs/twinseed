"""Run a small study with stand-in attempts, and kill this process at a point.

    python runner_child.py <study directory> <point>:<slot ID>

The point is `during` (inside the attempt), `before-finished` (its bundle and
report on disk, its finished event not yet written) or `torn` (half its
finished event written); `none` runs to the end.
"""

import os
import signal
import sys
from pathlib import Path

from twinseed import ledger, runner
from twinseed.grader import GraderImage, Verdict
from twinseed.runner import AttemptFinished, Result, Slot

SLOTS = [
    Slot(task=task, variant=variant, repetition=1)
    for task in ("one", "two")
    for variant in ("a", "b")
]
IMAGE = GraderImage("sha256:" + "0" * 64, "amd64")


def patch(slot: Slot) -> bytes:
    return f"a patch for {slot.id}\n".encode()


def main(directory: Path, kill: str) -> None:
    point, _, target = kill.partition(":")

    def attempt(slot: Slot, run_id: str) -> Result:
        if point == "during" and slot.id == target:
            os.kill(os.getpid(), signal.SIGKILL)
        verdict = Verdict(
            outcome="pass", reason="every required case passed",
            patch_digest="", image=IMAGE, cases={"test_x::test_x": "passed"},
            exit_status=0, report=f"<testsuites name='{run_id}'/>".encode(),
        )  # fmt: skip
        return Result("finished", None, None, patch(slot), verdict, tool_calls=3)

    append = ledger.append

    def append_or_die(log: Path, event: ledger.Event) -> None:
        if isinstance(event, AttemptFinished) and event.slot.id == target:
            if point == "before-finished":
                os.kill(os.getpid(), signal.SIGKILL)
            if point == "torn":
                line = event.model_dump_json().encode()
                with log.open("ab") as file:
                    file.write(line[: len(line) // 2])
                    file.flush()
                    os.fsync(file.fileno())
                os.kill(os.getpid(), signal.SIGKILL)
        append(log, event)

    ledger.append = append_or_die  # type: ignore[assignment]
    runner.run(directory, SLOTS, attempt, mode="scripted")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
