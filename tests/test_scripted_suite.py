"""The scripted suite: twelve canned attempts through the whole evaluator,
logged to MLflow from the ledger, exported, and reported.

`make scripted-suite` runs this file on its own.
"""

import json
from pathlib import Path

from mlflow import MlflowClient

from twinseed import (
    archive,
    ledger,
    messages,
    parcel_desk,
    protocol,
    report,
    study,
    tracking,
)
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

    # MLflow, logged from the ledger, gives the same totals.
    store = tmp_path / "mlflow"
    assert tracking.log(tmp_path, store) == 13
    client = MlflowClient(tracking_uri=f"sqlite:///{store / 'mlflow.db'}")
    experiment = client.get_experiment_by_name("scripted")
    assert experiment is not None
    passes = {"a": 0, "b": 0}
    for run in client.search_runs([experiment.experiment_id]):
        if run.data.tags["twinseed.kind"] == "attempt":
            assert run.data.tags["twinseed.mode"] == "scripted"
            passes[run.data.tags["twinseed.variant"]] += int(run.data.metrics["pass"])
    assert passes == {"a": 3, "b": 4}

    # So does the report, built from the export alone and checked against an
    # independent tally from the ledger.
    out = tmp_path / "export"
    tracking.export(store, "scripted", events[0]["run_id"], out)
    built = report.build(out)
    report.reconcile(built, report.tally(tmp_path / "ledger.jsonl"))
    assert built.totals == {"a": (3, 6), "b": (4, 6)}
    assert {pair.task: pair.outcome for pair in built.pairs} == {
        "timezone-boundary": "both",
        "duplicate-collection": "both",
        "empty-queue": "only A",
        "rounding-rule": "only B",
        "return-window-cutoff": "only B",
        "missing-receipt-field": "neither",
    }
    # B minus A over the six tasks: 0, 0, -1, +1, +1 and 0, so +1/6 and three
    # non-zero tasks, whose flipped sums are never nearer zero than 1: p = 1.
    assert built.pass_interval is not None and built.pass_test is not None
    assert built.pass_interval.estimate == 1 / 6
    assert (built.pass_test.p_value, built.pass_test.nonzero) == (1.0, 3)
    # Tokens are input plus output from each record. Return-window-cutoff A
    # timed out with its counts unreported, so that pair leaves the token
    # comparison, by name; the other five count, failures included.
    assert built.measures == {
        "a": {
            "attempts": 6, "passed": 3, "first_passed": 3, "tool_calls": 47,
            "elapsed_seconds": 1335.0, "token_attempts": 5, "tokens": 68380,
            "token_passed": 3,
        },
        "b": {
            "attempts": 6, "passed": 4, "first_passed": 4, "tool_calls": 52,
            "elapsed_seconds": 1136.0, "token_attempts": 5, "tokens": 91700,
            "token_passed": 3,
        },
    }  # fmt: skip
    assert [(a["task"], a["variant"]) for a in built.unavailable] == [
        ("return-window-cutoff", "a")
    ]
    # B minus A per task: -3010, -740, +34530, -1130 and -6330 tokens. Their
    # mean is +4664; no flip brings the sum nearer zero than 23320: p = 1.
    assert built.token_interval is not None and built.token_test is not None
    assert built.token_interval.estimate == 4664
    assert (built.token_test.p_value, built.token_test.nonzero) == (1.0, 5)
    # The demo's protocol cannot settle it: a token count is missing.
    rules = Path("studies/scripted/protocol.toml")
    decided = protocol.decide(
        built, protocol.load(rules.read_bytes()), ledger.digest(rules.read_bytes())
    )
    assert decided.verdict == "inconclusive"
    assert any("token count" in reason for reason in decided.reasons)
    html = report.render(built, decided)
    assert "<strong>Verdict: inconclusive</strong>" in html
    assert ">3/6<" in html and ">4/6<" in html
    assert ">13,676<" in html and ">18,340<" in html
    assert "<strong>+4,664 tokens</strong>" in html
    assert "p = 1.000, with 5 of 5 task differences non-zero" in html
    assert (
        "return-window-cutoff, A, repetition 1"
        in html.split("Token counts unavailable", 1)[1]
    )
    assert "<strong>+16.7 points</strong>" in html
    assert "p = 1.000, with 3 of 6 task differences non-zero" in html
    wins, regressions = html.split("Wins: B passed where A failed")[1].split(
        "Regressions: A passed where B failed"
    )
    assert "<li>return-window-cutoff</li>" in wins
    assert "<li>rounding-rule</li>" in wins
    assert "<li>empty-queue</li>" in regressions.split("</div>")[0]

    # Its archive rebuilds the same report, and the same verdict, offline.
    written = archive.write(tmp_path, store=store, clone=CLONE, protocol=rules)
    rebuilt, again, _ = archive.rebuild(written, tmp_path / "rebuilt")
    assert rebuilt.totals == built.totals
    assert again is not None and again.verdict == decided.verdict

    # The study is complete, so running it again adds nothing.
    before = (tmp_path / "ledger.jsonl").read_bytes()
    study.run(MANIFEST, tmp_path, clone=CLONE, image=image)
    assert (tmp_path / "ledger.jsonl").read_bytes() == before
