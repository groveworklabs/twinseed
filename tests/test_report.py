import json
import math
import re
import shutil
import tarfile
from pathlib import Path
from typing import Any

import pytest
from mlflow import MlflowClient
from test_tracking import study

from twinseed import archive, ledger, parcel_desk, report, runner, tracking
from twinseed.__main__ import main
from twinseed.report import ReportError
from twinseed.runner import INFRASTRUCTURE_FAILURE, Result, Slot
from twinseed.study import outcomes


def logged(
    tmp_path: Path, scheduled: tuple[str, ...] = ("one",)
) -> tuple[Path, Path, dict[str, Any]]:
    """A logged study in which only A passes task one: its directory, its
    MLflow store and its comparison event."""
    directory, store = tmp_path / "study", tmp_path / "mlflow"
    study(directory, scheduled)
    tracking.log(directory, store)
    [comparison] = [
        event
        for event in ledger.read(directory / "ledger.jsonl")
        if event["event"] == "comparison_started"
    ]
    return directory, store, comparison


def exported(
    tmp_path: Path, scheduled: tuple[str, ...] = ("one",)
) -> tuple[Path, Path]:
    directory, store, comparison = logged(tmp_path, scheduled)
    out = tmp_path / "export"
    tracking.export(store, comparison["study"], comparison["run_id"], out)
    return directory, out


def test_the_export_keeps_twinseeds_and_mlflows_run_ids(tmp_path: Path) -> None:
    directory, out = exported(tmp_path)

    rows = [
        json.loads(line) for line in (out / "export.jsonl").read_text().splitlines()
    ]
    finished = [
        event
        for event in ledger.read(directory / "ledger.jsonl")
        if event["event"] == "attempt_finished"
    ]
    assert [row["kind"] for row in rows] == [
        "comparison",
        "attempt",
        "attempt",
        "attempt",
    ]
    assert sorted(row["twinseed_run_id"] for row in rows[1:]) == sorted(
        event["run_id"] for event in finished
    )
    client = MlflowClient(tracking_uri=f"sqlite:///{tmp_path / 'mlflow' / 'mlflow.db'}")
    for row in rows:
        run = client.get_run(row["mlflow_run_id"])
        assert run.data.tags[tracking.RUN_ID] == row["twinseed_run_id"]
        for path in row["artifacts"]:
            assert (out / path).is_file()
    assert rows[0]["difference_b"] == "focused-assertion/v1"


def test_the_report_agrees_with_the_ledger_and_opens_offline(tmp_path: Path) -> None:
    directory, out = exported(tmp_path)

    built = report.build(out)
    report.reconcile(built, report.tally(directory / "ledger.jsonl"))
    html = report.render(built)

    assert built.totals == {"a": (1, 1), "b": (0, 1)}
    assert [pair.outcome for pair in built.pairs] == ["only A"]
    # One task gives no interval and no test.
    assert built.pass_interval is None and built.pass_test is None
    assert "Too few complete tasks for an interval or a test" in html
    # B's scored attempt reported no tokens, so no pair has both counts: the
    # token measures are unavailable, never zero, and B's attempt is named.
    assert built.measures["a"]["token_attempts"] == 0
    assert built.measures["a"]["tokens"] is None
    assert built.token_interval is None and built.token_test is None
    assert [(a["task"], a["variant"]) for a in built.unavailable] == [("one", "b")]
    assert "one, B, repetition 1" in html.split("Token counts unavailable", 1)[1]
    assert "<svg" in html and "<table>" in html
    # Nothing to fetch and nothing to run: it opens with the network off.
    assert not re.search(r"<script|https?://|//[a-z]|@import|url\(|src=", html)
    regressions = html.split("Regressions: A passed where B failed")[1]
    assert "<li>one</li>" in regressions.split("</div>")[0]
    for row in built.attempts:
        for path in row["artifacts"]:
            assert f'href="{path}"' in html


@pytest.mark.parametrize(
    "change", ["flip a pass", "drop an attempt", "drop a voided attempt", "tokens"]
)
def test_an_export_that_disagrees_with_the_ledger_fails_the_check(
    tmp_path: Path, change: str
) -> None:
    directory, out = exported(tmp_path)
    path = out / "export.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    [scored] = [row for row in rows if row["pass"] is True]
    [voided] = [row for row in rows if row["kind"] == "attempt" and not row["scored"]]
    if change == "flip a pass":
        scored["pass"] = False
    elif change == "drop an attempt":
        rows.remove(scored)
    elif change == "drop a voided attempt":
        rows.remove(voided)
        scored = voided
    else:
        scored["input_tokens"] -= 1
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))

    with pytest.raises(ReportError, match=scored["twinseed_run_id"]):
        report.reconcile(report.build(out), report.tally(directory / "ledger.jsonl"))


def test_the_command_writes_no_report_that_disagrees_with_the_ledger(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, store, _ = logged(tmp_path)
    out = tmp_path / "out"

    assert (
        main(["report", str(directory), "--store", str(store), "--out", str(out)]) == 0
    )
    assert "A passed 1 of 1." in capsys.readouterr().out
    (out / "report.html").unlink()

    # MLflow, a copy of the ledger, now says A's scored attempt failed.
    client = MlflowClient(tracking_uri=f"sqlite:///{store / 'mlflow.db'}")
    [passed] = [
        run
        for run in client.search_runs([client.search_experiments()[0].experiment_id])
        if run.data.metrics.get("pass") == 1.0
    ]
    client.log_metric(passed.info.run_id, "pass", 0.0, step=1)

    assert (
        main(["report", str(directory), "--store", str(store), "--out", str(out)]) == 1
    )
    assert "disagrees with the ledger" in capsys.readouterr().err
    assert not (out / "report.html").exists()


def test_a_scheduled_slot_that_never_ran_is_audited_and_its_pair_withheld(
    tmp_path: Path,
) -> None:
    directory, out = exported(tmp_path, scheduled=("one", "two"))

    built = report.build(out)
    report.reconcile(built, report.tally(directory / "ledger.jsonl"))

    assert [(s["task"], s["variant"], s["attempts"]) for s in built.slots] == [
        ("one", "a", 1),
        ("one", "b", 2),
        ("two", "a", 0),
        ("two", "b", 0),
    ]
    assert [(p.task, p.outcome) for p in built.pairs] == [
        ("one", "only A"),
        ("two", "incomplete"),
    ]
    assert built.totals == {"a": (1, 1), "b": (0, 1)}
    html = report.render(built)
    assert "Inconclusive: 1 of 2 pairs is incomplete" in html
    assert "not run" in html.split("Denominator audit")[1]


def test_a_ledger_from_before_the_schedule_was_recorded_still_logs_and_reports(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, store, out = tmp_path / "study", tmp_path / "mlflow", tmp_path / "out"
    study(directory)

    def lost(slot: Slot, run_id: str) -> Result:
        return Result(INFRASTRUCTURE_FAILURE, None, None, None, None)

    # A second task whose every try failed for the infrastructure.
    two = [
        Slot(task="two", variant="a", repetition=1),
        Slot(task="two", variant="b", repetition=1),
    ]
    runner.run(directory, two, lost, mode="scripted")
    # As a v0.1.0 ledger was: no schedule, and no re-grade field.
    log = directory / "ledger.jsonl"
    events = [json.loads(line) for line in log.read_text().splitlines()]
    for event in events:
        event.pop("tasks", None)
        event.pop("regraded", None)
    log.write_text("".join(json.dumps(event) + "\n" for event in events))

    tracking.log(directory, store)
    assert (
        main(["report", str(directory), "--store", str(store), "--out", str(out)]) == 0
    )
    assert "Inconclusive: 1 of 2 pairs incomplete" in capsys.readouterr().out

    built = report.build(out)
    assert [(pair.task, pair.outcome) for pair in built.pairs] == [
        ("one", "only A"),
        ("two", "incomplete"),
    ]
    assert outcomes(directory) == {("one", 1): {"a": True, "b": False}, ("two", 1): {}}


def test_counts_and_times_read_as_people_write_them() -> None:
    assert report._tokens(13676.0) == "13,676"
    assert report._tokens(-4663.6, signed=True) == "−4,664"
    assert report._tokens(math.inf, signed=True) == "+∞"
    assert report._duration(1335.0) == "22 min 15 s"
    assert report._duration(3725.0) == "1 h 2 min"


def test_an_export_from_before_the_last_attempts_were_logged_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, store, comparison = logged(tmp_path)

    def lost(slot: Slot, run_id: str) -> Result:
        return Result(INFRASTRUCTURE_FAILURE, None, None, None, None)

    # The study goes on after it was logged, and is not logged again.
    two = [Slot(task="two", variant="a", repetition=1)]
    runner.run(directory, two, lost, mode="scripted")
    out = tmp_path / "out"

    assert (
        main(["report", str(directory), "--store", str(store), "--out", str(out)]) == 1
    )
    assert "disagrees with the ledger" in capsys.readouterr().err
    with pytest.raises(ReportError, match="the report has nothing"):
        archive.write(directory, store=store, clone=parcel_desk.clone_path())

    # An archive put together by hand from the stale export does not rebuild.
    staged = tmp_path / "staged" / comparison["study"]
    tracking.export(store, comparison["study"], comparison["run_id"], staged / "export")
    shutil.copy(directory / "ledger.jsonl", staged / "ledger.jsonl")
    stale = tmp_path / "stale.tar.gz"
    with tarfile.open(stale, "w:gz") as tar:
        tar.add(staged, arcname=comparison["study"])
    assert main(["rebuild", str(stale), "--out", str(tmp_path / "rebuilt")]) == 1
    assert "disagrees with the ledger" in capsys.readouterr().err


def test_an_export_of_a_run_left_unfinished_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, store = tmp_path / "study", tmp_path / "mlflow"
    study(directory)

    def crash(*args: Any, **kwargs: Any) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(MlflowClient, "set_terminated", crash)
    with pytest.raises(KeyboardInterrupt):
        tracking.log(directory, store)
    [comparison] = [
        e for e in ledger.read(directory / "ledger.jsonl")
        if e["event"] == "comparison_started"
    ]  # fmt: skip

    with pytest.raises(tracking.TrackingError, match="run `twinseed log`"):
        tracking.export(
            store, comparison["study"], comparison["run_id"], tmp_path / "out"
        )
