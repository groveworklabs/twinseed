import json
import shutil
import signal
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
from mlflow import MlflowClient

from twinseed import ledger, parcel_desk, report, scripted, study, tracking
from twinseed.__main__ import main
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


def test_a_second_run_of_a_study_in_progress_stops_and_writes_nothing(
    tmp_path: Path,
    image: GraderImage,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    canned = scripted.driver
    second: dict[str, object] = {}

    def driver(directory: Path) -> scripted.Driver:
        drive = canned(directory)

        def meanwhile(slot: Slot, run_id: str) -> tuple[dict[str, Any], bytes | None]:
            # While the first run is in its first attempt, start another.
            if not second:
                log = tmp_path / "ledger.jsonl"
                before = log.read_bytes()
                second["exit"] = main(
                    ["run", str(MANIFEST), "--directory", str(tmp_path)]
                )
                second["ledger unchanged"] = log.read_bytes() == before
            return drive(slot, run_id)

        return meanwhile

    monkeypatch.setattr(scripted, "driver", driver)

    study.run(MANIFEST, tmp_path, clone=CLONE, image=image)

    assert second == {"exit": 1, "ledger unchanged": True}
    assert "is already running" in capsys.readouterr().err
    finished = [
        event
        for event in ledger.read(tmp_path / "ledger.jsonl")
        if event["event"] == "attempt_finished"
    ]
    assert len(finished) == 12
    assert len({event["run_id"] for event in finished}) == 12


def test_a_run_killed_part_way_releases_the_study_for_its_resume(
    tmp_path: Path, image: GraderImage
) -> None:
    killed = "empty-queue/b/1"
    child = Path(__file__).with_name("study_child.py")

    stopped = subprocess.run(
        [sys.executable, str(child), str(tmp_path), image.id, image.architecture,
         killed],
        capture_output=True, timeout=300,
    )  # fmt: skip
    assert stopped.returncode == -signal.SIGKILL, stopped.stderr.decode()

    study.run(MANIFEST, tmp_path, clone=CLONE, image=image)

    finished = [
        event
        for event in ledger.read(tmp_path / "ledger.jsonl")
        if event["event"] == "attempt_finished"
    ]
    for slot in {Slot(**event["slot"]).id for event in finished}:
        tries = [e for e in finished if Slot(**e["slot"]).id == slot]
        assert sum(e["stop_reason"] != "infrastructure_failure" for e in tries) == 1
    lost = [e for e in finished if Slot(**e["slot"]).id == killed]
    assert [e["stop_reason"] for e in lost] == [
        "infrastructure_failure",
        "tool_budget_exhausted",
    ]
    assert len(study.outcomes(tmp_path)) == 6


def test_a_scripted_study_with_a_missing_attempt_or_patch_is_refused(
    tmp_path: Path, image: GraderImage
) -> None:
    definition = tmp_path / "definition"
    definition.mkdir()
    shutil.copy(MANIFEST, definition / "manifest.toml")
    canned = tomllib.loads((MANIFEST.parent / "attempts.toml").read_text())
    del canned["timezone-boundary"]["b"]
    lines = []
    for task, variants in canned.items():
        for variant, fields in variants.items():
            if "patch" in fields:
                fields["patch"] = str((MANIFEST.parent / fields["patch"]).resolve())
            if (task, variant) == ("rounding-rule", "a"):
                fields["patch"] = "patches/rounding-rule-gone.patch"
            lines.append(f"[{task}.{variant}]")
            lines += [f"{key} = {json.dumps(value)}" for key, value in fields.items()]
    (definition / "attempts.toml").write_text("\n".join(lines) + "\n")

    with pytest.raises(StudyError) as refused:
        study.run(definition / "manifest.toml", tmp_path / "study", clone=CLONE,
                  image=image)  # fmt: skip

    assert "no attempt for timezone-boundary.b" in str(refused.value)
    assert "no patch patches/rounding-rule-gone.patch" in str(refused.value)
    assert not (tmp_path / "study" / "ledger.jsonl").exists()
