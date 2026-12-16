"""Twinseed's reader gives every case in the pinned cases file its outcome."""

import copy
import json
from collections.abc import Iterator
from typing import Any

import pytest
from jsonschema import ValidationError

from twinseed import parcel_desk
from twinseed.messages import Reader

CONTRACT = parcel_desk.clone_path() / "contract"
CASES = json.loads((CONTRACT / "cases.json").read_text(encoding="utf-8"))["cases"]
# The three messages Twinseed reads.
TWINSEEDS = {"attempt_record/v1", "governance_case/v1", "preview_listing/v1"}


@pytest.fixture(scope="module")
def reader() -> Reader:
    return Reader(parcel_desk.clone_path())


def message_of(example: str) -> str:
    # Paths are messages/<name>/<version>/examples/<outcome>/<file>.json.
    return "/".join(example.split("/")[1:3])


def load(example: str) -> Any:
    return json.loads((CONTRACT / example).read_text(encoding="utf-8"))


def objects(document: Any) -> Iterator[dict[str, Any]]:
    """Every object in `document`, at every depth, inside arrays too."""
    if isinstance(document, dict):
        yield document
        for value in document.values():
            yield from objects(value)
    elif isinstance(document, list):
        for item in document:
            yield from objects(item)


def test_the_cases_cover_twinseeds_messages() -> None:
    assert TWINSEEDS <= {message_of(case["example"]) for case in CASES}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["example"])
def test_each_case_gets_its_outcome(case: dict[str, str], reader: Reader) -> None:
    message = message_of(case["example"])
    document = load(case["example"])

    if case["outcome"] == "deny":
        with pytest.raises(ValidationError):
            reader.read(document, message)
        return

    assert case["outcome"] == "accept"
    assert reader.read(document, message) == document
    # One unknown property at a time, at each object level.
    for index in range(len(list(objects(document)))):
        variant = copy.deepcopy(document)
        list(objects(variant))[index]["x_unknown_property"] = True
        assert reader.read(variant, message) == variant, index


def test_a_message_of_another_kind_is_refused(reader: Reader) -> None:
    attempt = load("messages/attempt_record/v1/examples/accept/finished.json")

    with pytest.raises(ValidationError):
        reader.read(attempt, "governance_case/v1")


def test_trim_keeps_only_the_fields_the_pinned_schema_defines(reader: Reader) -> None:
    sent = {
        "run_id": "r1",
        "reasoning": "first I will read the tests",
        "tool_events": [
            {"tool": "read_file", "at": "2026-12-16T10:00:00Z", "thinking": "hm"}
        ],
        "harness": {"revision": "abc", "failed_check_setting": "f/v1", "note": "x"},
    }

    assert reader.trim(sent, "attempt_record/v1") == {
        "run_id": "r1",
        "tool_events": [{"tool": "read_file", "at": "2026-12-16T10:00:00Z"}],
        "harness": {"revision": "abc", "failed_check_setting": "f/v1"},
    }
