import json
import re
from pathlib import Path
from typing import Literal

from twinseed import ledger


class Noted(ledger.Event):
    event: Literal["noted"] = "noted"
    note: str


def test_each_event_is_appended_as_one_line_after_the_last(tmp_path: Path) -> None:
    log = tmp_path / "ledger.jsonl"

    ledger.append(log, Noted(note="first"))
    ledger.append(log, Noted(note="second"))

    lines = [json.loads(line) for line in log.read_text().splitlines()]
    assert [line["note"] for line in lines] == ["first", "second"]
    assert all(line["format"] == "twinseed-ledger/v1" for line in lines)
    assert all(re.fullmatch(ledger.UTC_TIME, line["at"]) for line in lines)
