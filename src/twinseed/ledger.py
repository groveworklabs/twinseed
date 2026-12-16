"""The ledger: one append-only JSON Lines event log per study, the record of truth.

Only this module writes to it. Each line is one event, flushed and synced to
disk before `append` returns. A line is never edited or deleted. MLflow, the
export and the report are built from the ledger, never the other way round.
"""

import hashlib
import json
import os
from datetime import UTC, datetime
from io import BufferedReader
from pathlib import Path
from typing import Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

# Every event names its format, so an archive can always be read by the
# version that wrote it.
FORMAT: Final = "twinseed-ledger/v1"
UTC_TIME = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$"


def now() -> str:
    return utc(datetime.now(UTC))


def utc(moment: datetime) -> str:
    """A time as the ledger and every record write it: UTC, to the second."""
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def digest(data: bytes | BufferedReader) -> str:
    """The `sha256:` digest of some bytes, or of an open file, read in chunks."""
    if isinstance(data, bytes):
        return f"sha256:{hashlib.sha256(data).hexdigest()}"
    return f"sha256:{hashlib.file_digest(data, 'sha256').hexdigest()}"


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    format: Literal["twinseed-ledger/v1"] = FORMAT
    at: str = Field(default_factory=now, pattern=UTC_TIME)


def append(ledger: Path, event: Event) -> None:
    created = not ledger.exists()
    with ledger.open("a", encoding="utf-8") as log:
        log.write(event.model_dump_json() + "\n")
        log.flush()
        os.fsync(log.fileno())
    if created:
        sync_directory(ledger.parent)


def read(ledger: Path, *, repair: bool = True) -> list[dict[str, Any]]:
    """Every whole event in the ledger, in order.

    A crash part-way through `append` can leave a half-written last line,
    with no line end. It was never an event, so it is skipped, and with
    `repair` it is also cut off, so the next event starts on a line of its
    own. Any other line that is not an event is an error.
    """
    if not ledger.exists():
        return []
    data = ledger.read_bytes()
    whole = data[: data.rfind(b"\n") + 1]
    if repair and len(whole) < len(data):
        with ledger.open("r+b") as log:
            log.truncate(len(whole))
            os.fsync(log.fileno())
    return [json.loads(line) for line in whole.splitlines()]


def write_file(path: Path, data: bytes) -> None:
    """Write a file beside the ledger and sync it, so an event can refer to it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    sync_directory(path.parent)


def sync_directory(directory: Path) -> None:
    # A new file survives a crash only once the directory naming it is synced.
    descriptor = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
