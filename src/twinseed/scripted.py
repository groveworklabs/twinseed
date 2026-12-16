"""The scripted driver: canned attempts that test the evaluator, with no agent.

A scripted study keeps them in `attempts.toml` beside its manifest, one table
per task and variant:

    [timezone-boundary.a]
    stop_reason = "finished"
    patch = "patches/timezone-boundary-a.patch"   # absent: no patch
    seconds = 140                                 # how long it took
    tool_calls = 6
    input_tokens = 5200                           # absent: unavailable
    output_tokens = 950

Each attempt gives back an attempt_record/v1, which reports no harness: no
workflow harness ran it.
"""

import hashlib
import tomllib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from twinseed.runner import Slot

Driver = Callable[[Slot, str], tuple[dict[str, Any], bytes | None]]
TOOLS = ("read_file", "edit_file", "run_command")


class Canned(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    stop_reason: str = Field(min_length=1)
    patch: str | None = None
    seconds: int = Field(ge=0)
    tool_calls: int = Field(ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)


def driver(directory: Path) -> Driver:
    data = tomllib.loads((directory / "attempts.toml").read_text(encoding="utf-8"))
    canned = {
        (task, variant): Canned.model_validate(attempt)
        for task, variants in data.items()
        for variant, attempt in variants.items()
    }

    def drive(slot: Slot, run_id: str) -> tuple[dict[str, Any], bytes | None]:
        attempt = canned[slot.task, slot.variant]
        patch = (
            None if attempt.patch is None else (directory / attempt.patch).read_bytes()
        )
        start = datetime.now(UTC).replace(microsecond=0)
        record: dict[str, Any] = {
            "message": "attempt_record/v1",
            "run_id": run_id,
            "task_id": slot.task,
            "stop_reason": attempt.stop_reason,
            "started_at": _utc(start),
            "ended_at": _utc(start + timedelta(seconds=attempt.seconds)),
            "tool_events": [
                {
                    "tool": TOOLS[call % len(TOOLS)],
                    "at": _utc(start + timedelta(seconds=call)),
                }
                for call in range(attempt.tool_calls)
            ],
        }
        if patch is not None:
            record["patch_digest"] = f"sha256:{hashlib.sha256(patch).hexdigest()}"
        for count in ("input_tokens", "output_tokens"):
            if (value := getattr(attempt, count)) is not None:
                record[count] = value
        return record, patch

    return drive


def _utc(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")
