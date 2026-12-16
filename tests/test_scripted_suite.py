"""The scripted suite: twelve canned attempts through the whole evaluator.

`make scripted-suite` runs this file on its own.
"""

import json
from pathlib import Path

from twinseed import ledger, messages, parcel_desk, study
from twinseed.grader import GraderImage

CLONE = parcel_desk.clone_path()
MANIFEST = Path("studies/scripted/manifest.toml")


def test_the_scripted_study_gives_3_of_6_for_a_and_4_of_6_for_b(
    tmp_path: Path, image: GraderImage
) -> None:
    study.run(MANIFEST, tmp_path, clone=CLONE, image=image)

    assert study.outcomes(tmp_path) == {
        ("timezone-boundary", 1): {"a": True, "b": True},
        ("duplicate-collection", 1): {"a": True, "b": True},
        ("empty-queue", 1): {"a": True, "b": False},
        ("rounding-rule", 1): {"a": False, "b": True},
        ("return-window-cutoff", 1): {"a": False, "b": True},
        ("missing-receipt-field", 1): {"a": False, "b": False},
    }

    events = ledger.read(tmp_path / "ledger.jsonl")
    assert [event["event"] for event in events[:2]] == [
        "comparison_started",
        "attempt_started",
    ]
    finished = [event for event in events if event["event"] == "attempt_finished"]
    assert len(finished) == 12
    reader = messages.Reader(CLONE)
    for event in finished:
        assert event["mode"] == "scripted"
        assert event["rejected"] is None
        record = json.loads((tmp_path / event["record"]).read_text())
        assert reader.read(record, "attempt_record/v1") == record
        assert record["run_id"] == event["run_id"]
    # A timed-out attempt's unreported tokens stay unavailable, not zero.
    [timed_out] = [event for event in finished if event["stop_reason"] == "timed_out"]
    assert timed_out["input_tokens"] is None
    assert timed_out["verdict"]["outcome"] == "fail"

    started = [event for event in events if event["event"] == "attempt_started"]
    firsts = [event["slot"]["variant"] for event in started[::2]]
    assert sorted(firsts) == ["a", "a", "a", "b", "b", "b"]

    # The study is complete, so running it again adds nothing.
    before = (tmp_path / "ledger.jsonl").read_bytes()
    study.run(MANIFEST, tmp_path, clone=CLONE, image=image)
    assert (tmp_path / "ledger.jsonl").read_bytes() == before
