import json
from pathlib import Path
from typing import Any

import pytest
from mlflow import MlflowClient
from mlflow.entities import Run

from twinseed import experiment, ledger, parcel_desk, runner, tracking
from twinseed.grader import GraderImage, Verdict
from twinseed.runner import INFRASTRUCTURE_FAILURE, AttemptStarted, Result, Slot

CLONE = parcel_desk.clone_path()
MANIFEST = Path("studies/scripted/manifest.toml")
# Only the image ID is compared when a comparison starts, so none is built.
IMAGE = GraderImage(
    experiment.load(MANIFEST.read_bytes()).inputs.grader_image["arm64"], "arm64"
)
PROMPT = "sha256:" + "c" * 64
TOOL_EVENTS = [
    {"tool": "read_file", "at": "2026-12-16T10:00:01Z"},
    {"tool": "edit_file", "at": "2026-12-16T10:00:02Z"},
]


def verdict(outcome: str) -> Verdict:
    return Verdict(
        outcome=outcome, reason=outcome, patch_digest="", image=IMAGE,  # type: ignore[arg-type]
        cases={"test_x::test_x": "passed" if outcome == "pass" else "failed"},
        exit_status=0 if outcome == "pass" else 1, report=b"<testsuites/>",
    )  # fmt: skip


def study(directory: Path, scheduled: tuple[str, ...] = ("one",)) -> None:
    """A comparison of task one: A passes; B fails for the infrastructure,
    then its retry fails the checks, with no token counts reported. Any other
    task scheduled never runs."""
    directory.mkdir()
    experiment.start(
        MANIFEST, ledger_path=directory / "ledger.jsonl", clone=CLONE, image=IMAGE,
        tasks=list(scheduled),
    )  # fmt: skip
    tried: list[Slot] = []

    def attempt(slot: Slot, run_id: str) -> Result:
        tried.append(slot)
        if slot.variant == "b" and tried.count(slot) == 1:
            return Result(INFRASTRUCTURE_FAILURE, None, None, None, None)
        record = {"run_id": run_id, "tool_events": TOOL_EVENTS}
        if slot.variant == "a":
            return Result(
                "finished", record, None, b"a patch\n", verdict("pass"),
                input_tokens=100, output_tokens=20, tool_calls=2,
                elapsed_seconds=30.0, prompt_digest=PROMPT,
            )  # fmt: skip
        return Result("timed_out", record, None, b"", verdict("fail"), tool_calls=2)

    slots = [
        Slot(task="one", variant="a", repetition=1),
        Slot(task="one", variant="b", repetition=1),
    ]
    runner.run(directory, slots, attempt, mode="scripted")


def runs(store: Path) -> dict[str, Run]:
    client = MlflowClient(tracking_uri=f"sqlite:///{store / 'mlflow.db'}")
    found = client.get_experiment_by_name("scripted")
    assert found is not None
    every = client.search_runs([found.experiment_id])
    return {run.data.tags[tracking.RUN_ID]: run for run in every}


def ledger_runs(directory: Path) -> list[dict[str, Any]]:
    return [
        event
        for event in ledger.read(directory / "ledger.jsonl")
        if event["event"] == "attempt_finished"
    ]


def test_each_attempt_is_a_child_run_with_its_tags_metrics_and_artifacts(
    tmp_path: Path,
) -> None:
    study(tmp_path / "study")
    store = tmp_path / "mlflow"

    assert tracking.log(tmp_path / "study", store) == 4

    logged = runs(store)
    [opened] = [
        event
        for event in ledger.read(tmp_path / "study" / "ledger.jsonl")
        if event["event"] == "comparison_started"
    ]
    parent = logged[opened["run_id"]]
    tags = parent.data.tags
    assert tags["twinseed.kind"] == "comparison"
    assert tags["twinseed.manifest_digest"] == opened["manifest_digest"]
    assert tags["twinseed.difference"] == "failed_check_setting"
    assert json.loads(tags["twinseed.variant.b"]) == opened["variants"]["b"]
    assert tags["twinseed.task_manifest_sha256"] == opened["inputs"]["task_manifest"]
    assert parent.inputs is not None
    [dataset] = parent.inputs.dataset_inputs
    assert dataset.dataset.name == "task-manifest"
    assert dataset.dataset.digest == opened["inputs"]["task_manifest"][7:43]
    assert json.loads(dataset.dataset.source)["path"] == "tasks/manifest.json"

    passed, lost, retry = ledger_runs(tmp_path / "study")
    client = MlflowClient(tracking_uri=f"sqlite:///{store / 'mlflow.db'}")
    for event in (passed, lost, retry):
        child = logged[event["run_id"]]
        assert child.info.status == "FINISHED"
        assert child.data.tags["mlflow.parentRunId"] == parent.info.run_id
        assert child.data.tags["twinseed.slot"] == Slot(**event["slot"]).id
        assert child.data.tags["twinseed.attempt"] == str(event["attempt"])
        assert child.data.tags["twinseed.mode"] == "scripted"

    a = logged[passed["run_id"]]
    assert a.data.tags["twinseed.prompt_digest"] == PROMPT
    assert a.data.metrics == {
        "input_tokens": 100.0,
        "output_tokens": 20.0,
        "elapsed_seconds": 30.0,
        "tool_calls": 2.0,
        "pass": 1.0,
    }
    artifacts = {item.path for item in client.list_artifacts(a.info.run_id)}
    assert artifacts == {
        "candidate.patch",
        "tool_events.json",
        "attempt_record.json",
        "report.xml",
    }
    events = client.download_artifacts(a.info.run_id, "tool_events.json", str(tmp_path))
    assert json.loads(Path(events).read_text()) == TOOL_EVENTS
    patch = client.download_artifacts(a.info.run_id, "candidate.patch", str(tmp_path))
    assert Path(patch).read_bytes() == b"a patch\n"

    # Unreported tokens are unavailable, so they are not logged as zero, and an
    # attempt that failed for the infrastructure has no pass to count.
    assert logged[retry["run_id"]].data.metrics == {"tool_calls": 2.0, "pass": 0.0}
    assert logged[retry["run_id"]].data.tags["twinseed.supersedes"] == lost["run_id"]
    assert logged[lost["run_id"]].data.metrics == {}
    assert logged[lost["run_id"]].data.tags["twinseed.scored"] == "false"


def test_logging_again_creates_no_duplicate(tmp_path: Path) -> None:
    study(tmp_path / "study")
    store = tmp_path / "mlflow"
    tracking.log(tmp_path / "study", store)
    first = runs(store)

    assert tracking.log(tmp_path / "study", store) == 0

    again = runs(store)
    assert again.keys() == first.keys()
    assert {key: run.info.run_id for key, run in again.items()} == {
        key: run.info.run_id for key, run in first.items()
    }


def test_a_run_left_unfinished_by_a_crash_is_completed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    study(tmp_path / "study")
    store = tmp_path / "mlflow"
    finish = MlflowClient.set_terminated

    def crash(*args: Any, **kwargs: Any) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(MlflowClient, "set_terminated", crash)
    with pytest.raises(KeyboardInterrupt):
        tracking.log(tmp_path / "study", store)
    stopped = runs(store)
    assert sorted(run.info.status for run in stopped.values()) == ["RUNNING", "RUNNING"]

    monkeypatch.setattr(MlflowClient, "set_terminated", finish)
    tracking.log(tmp_path / "study", store)

    logged = runs(store)
    assert len(logged) == 4
    assert {run.info.status for run in logged.values()} == {"FINISHED"}
    for key, run in stopped.items():
        assert logged[key].info.run_id == run.info.run_id
    client = MlflowClient(tracking_uri=f"sqlite:///{store / 'mlflow.db'}")
    passed = logged[ledger_runs(tmp_path / "study")[0]["run_id"]]
    for metric in passed.data.metrics:
        assert len(client.get_metric_history(passed.info.run_id, metric)) == 1
    [parent] = [
        run for run in logged.values() if run.data.tags["twinseed.kind"] == "comparison"
    ]
    assert parent.inputs is not None and len(parent.inputs.dataset_inputs) == 1


def test_logging_never_writes_the_ledger(tmp_path: Path) -> None:
    study(tmp_path / "study")
    log = tmp_path / "study" / "ledger.jsonl"
    # An attempt still running, and a half-written event after it.
    ledger.append(
        log,
        AttemptStarted(
            run_id="still-running", slot=Slot(task="one", variant="a", repetition=2),
            attempt=1, mode="scripted", supersedes=None,
        ),
    )  # fmt: skip
    with log.open("ab") as file:
        file.write(b'{"event": "attempt_fin')
    before = log.read_bytes()

    tracking.log(tmp_path / "study", tmp_path / "mlflow")

    assert log.read_bytes() == before
    assert "still-running" not in runs(tmp_path / "mlflow")
