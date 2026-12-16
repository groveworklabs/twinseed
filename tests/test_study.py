from pathlib import Path
from typing import Any

import pytest
from mlflow import MlflowClient

from twinseed import ledger, parcel_desk, report, scripted, study, tracking
from twinseed.experiment import Sampling, Variant, load
from twinseed.grader import GraderImage
from twinseed.runner import Slot
from twinseed.study import StudyError, check_record

CLONE = parcel_desk.clone_path()
MANIFEST = Path("studies/scripted/manifest.toml")
SLOT = Slot(task="empty-queue", variant="b", repetition=1)
LIVE = Variant(
    latticevine_revision="1" * 40,
    failed_check_setting="focused-assertion/v1",
    model="a-local-model",
    context_window=32768,
    max_output_tokens=4096,
    sampling=Sampling(temperature=0.7, top_p=0.8, top_k=20, min_p=0.0,
                      repeat_penalty=1.05),
    tool_call_cap=20,
    time_cap_seconds=600,
)  # fmt: skip
RAN = {
    "revision": "1" * 40,
    "failed_check_setting": "focused-assertion/v1",
    "model": "a-local-model",
}


def record(**changes: Any) -> dict[str, Any]:
    return {"task_id": "empty-queue", "harness": RAN, **changes}


def test_a_live_record_that_reports_what_its_variant_declares_is_kept() -> None:
    assert check_record(record(), slot=SLOT, variant=LIVE, mode="live") is None


@pytest.mark.parametrize(
    ("changed", "problem"),
    [
        ({"harness": None}, "does not report what ran"),
        ({"harness": {**RAN, "revision": "2" * 40}}, "reports revision"),
        (
            {"harness": {**RAN, "failed_check_setting": "head-of-log/v1"}},
            "reports failed_check_setting 'head-of-log/v1', but variant b declares",
        ),
        ({"harness": {**RAN, "model": "another-model"}}, "reports model"),
        ({"harness": {k: v for k, v in RAN.items() if k != "model"}}, "reports model"),
        ({"task_id": "rounding-rule"}, "for task rounding-rule"),
    ],
)
def test_a_live_record_that_does_not_report_its_variant_is_rejected(
    changed: dict[str, Any], problem: str
) -> None:
    found = record(**changed)
    if found["harness"] is None:
        del found["harness"]

    rejected = check_record(found, slot=SLOT, variant=LIVE, mode="live")

    assert rejected is not None and problem in rejected


def test_a_scripted_record_reports_no_harness() -> None:
    variant = load(MANIFEST.read_bytes()).b
    scripted_record = {"task_id": "empty-queue"}

    assert (
        check_record(scripted_record, slot=SLOT, variant=variant, mode="scripted")
        is None
    )
    assert check_record(record(), slot=SLOT, variant=variant, mode="scripted")


def test_a_rejected_attempt_is_neither_graded_nor_scored_and_is_retried_once(
    tmp_path: Path, image: GraderImage, monkeypatch: pytest.MonkeyPatch
) -> None:
    canned = scripted.driver

    def driver(directory: Path) -> scripted.Driver:
        drive = canned(directory)

        def misreport(slot: Slot, run_id: str) -> tuple[dict[str, Any], bytes | None]:
            found, patch = drive(slot, run_id)
            if slot.id == "timezone-boundary/a/1":
                found["harness"] = RAN
            if slot.id == "timezone-boundary/b/1":
                del found["tool_events"]
            return found, patch

        return misreport

    monkeypatch.setattr(scripted, "driver", driver)

    study.run(MANIFEST, tmp_path, clone=CLONE, image=image)

    # The pair is still scheduled, with neither side scored.
    assert study.outcomes(tmp_path)[("timezone-boundary", 1)] == {}
    finished = [
        event
        for event in ledger.read(tmp_path / "ledger.jsonl")
        if event["event"] == "attempt_finished"
        and event["slot"]["task"] == "timezone-boundary"
    ]
    assert len(finished) == 4
    for event in finished:
        assert event["verdict"] is None and event["report"] is None
        assert event["bundle"] is not None
    reasons = {event["slot"]["variant"]: event["rejected"] for event in finished}
    assert "reports revision" in reasons["a"]
    assert (
        "not an attempt_record/v1: 'tool_events' is a required property"
        in (reasons["b"])
    )


def test_only_a_scripted_study_runs_yet(tmp_path: Path, image: GraderImage) -> None:
    live = tmp_path / "manifest.toml"
    live.write_text(
        MANIFEST.read_text().replace('mode = "scripted"', 'mode = "recorded"')
    )

    with pytest.raises(StudyError, match="only a scripted study"):
        study.run(live, tmp_path / "study", clone=CLONE, image=image)


def test_a_ledger_holds_one_comparison(tmp_path: Path, image: GraderImage) -> None:
    log = tmp_path / "ledger.jsonl"
    log.write_text('{"event": "comparison_started", "manifest_digest": "sha256:0"}\n')

    with pytest.raises(StudyError, match="another manifest"):
        study.run(MANIFEST, tmp_path, clone=CLONE, image=image)


def test_an_attempt_cut_off_by_a_cap_fails_though_its_patch_passes(
    tmp_path: Path, image: GraderImage, monkeypatch: pytest.MonkeyPatch
) -> None:
    canned = scripted.driver
    caps = {"a": "timed_out", "b": "tool_budget_exhausted"}

    def driver(directory: Path) -> scripted.Driver:
        drive = canned(directory)

        def cut_off(slot: Slot, run_id: str) -> tuple[dict[str, Any], bytes | None]:
            found, patch = drive(slot, run_id)
            if slot.task == "timezone-boundary":
                found["stop_reason"] = caps[slot.variant]
            return found, patch

        return cut_off

    monkeypatch.setattr(scripted, "driver", driver)

    study.run(MANIFEST, tmp_path, clone=CLONE, image=image)

    # The grader's verdict on each correct patch is still recorded.
    events = ledger.read(tmp_path / "ledger.jsonl")
    cut = {
        event["stop_reason"]: event
        for event in events
        if event["event"] == "attempt_finished"
        and event["slot"]["task"] == "timezone-boundary"
    }
    assert {stop: event["verdict"]["outcome"] for stop, event in cut.items()} == {
        "timed_out": "pass",
        "tool_budget_exhausted": "pass",
    }
    # But neither attempt counts as a pass, in the ledger, MLflow or the report.
    assert study.outcomes(tmp_path)[("timezone-boundary", 1)] == {
        "a": False,
        "b": False,
    }
    store = tmp_path / "mlflow"
    tracking.log(tmp_path, store)
    client = MlflowClient(tracking_uri=f"sqlite:///{store / 'mlflow.db'}")
    experiment = client.get_experiment_by_name("scripted")
    assert experiment is not None
    for event in cut.values():
        [run] = client.search_runs(
            [experiment.experiment_id],
            f"tags.`twinseed.run_id` = '{event['run_id']}'",
        )
        assert run.data.metrics["pass"] == 0.0
    out = tmp_path / "export"
    tracking.export(store, "scripted", events[0]["run_id"], out)
    built = report.build(out)
    report.reconcile(built, report.tally(tmp_path / "ledger.jsonl"))
    assert built.totals == {"a": (2, 6), "b": (3, 6)}
    assert {p.task: p.outcome for p in built.pairs}["timezone-boundary"] == "neither"
