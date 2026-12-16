"""The ledger: one append-only JSON Lines event log per study, the record of truth.

Only `append` writes to it. Each line is one event, flushed and synced to
disk before `append` returns. A line is never edited or deleted. MLflow, the
export and the report are built from the ledger, never the other way round.
"""

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

# Every event names its format, so an archive can always be read by the
# version that wrote it.
FORMAT: Final = "twinseed-ledger/v1"
UTC_TIME = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    format: Literal["twinseed-ledger/v1"] = FORMAT
    at: str = Field(default_factory=now, pattern=UTC_TIME)


def append(ledger: Path, event: Event) -> None:
    with ledger.open("a", encoding="utf-8") as log:
        log.write(event.model_dump_json() + "\n")
        log.flush()
        os.fsync(log.fileno())
