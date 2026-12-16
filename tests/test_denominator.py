"""Retries, grader faults, incomplete pairs and the denominator audit, on the
scripted study run once with three faults planted:

- duplicate-collection A: Twinseed kills its driver at the cap plus one minute
  on the first try, and the retry passes;
- timezone-boundary B: the grader faults once, and the re-grade passes;
- rounding-rule A: the grader faults on both gradings, so its pair is
  incomplete.
"""

import subprocess
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from mlflow import MlflowClient

from twinseed import (
    grader,
    ledger,
    parcel_desk,
    qualification,
    report,
    scripted,
    study,
    tasks,
    tracking,
)
from twinseed.__main__ import main
from twinseed.grader import GraderImage, Verdict
from twinseed.runner import Slot

CLONE = parcel_desk.clone_path()
MANIFEST = Path("studies/scripted/manifest.toml")
PATCHES = MANIFEST.parent / "patches"
FAULT = "docker could not start the grader container"
KILLED = "duplicate-collection/a/1"
REGRADED = "timezone-boundary/b/1"
UNGRADABLE = "rounding-rule/a/1"


@dataclass(frozen=True)
class Faulted:
    directory: Path
    store: Path
    export: Path
    driven: Counter[str]
    graded: Counter[bytes]


@pytest.fixture(scope="module")
def faulted(tmp_path_factory: pytest.TempPathFactory, image: GraderImage) -> Faulted:
    root = tmp_path_factory.mktemp("faulted")
    directory = root / "study"
    driven: Counter[str] = Counter()
    graded: Counter[bytes] = Counter()
    canned, once = scripted.driver, grader._grade_once
    faults = {
        (PATCHES / "timezone-boundary-b.patch").read_bytes(): 1,
        (PATCHES / "rounding-rule-a.patch").read_bytes(): 2,
    }

    def driver(directory: Path) -> scripted.Driver:
        drive = canned(directory)

        def killed_once(slot: Slot, run_id: str) -> tuple[dict[str, Any], bytes | None]:
            driven[slot.id] += 1
            if slot.id == KILLED and driven[slot.id] == 1:
                raise subprocess.TimeoutExpired(["latticevine"], 660)
            return drive(slot, run_id)

        return killed_once

    def grade_once(candidate: bytes, *args: Any) -> Verdict:
        graded[candidate] += 1
        if graded[candidate] <= faults.get(candidate, 0):
            return Verdict(
                outcome="grader_failure", reason=FAULT,
                patch_digest=ledger.digest(candidate), image=args[4],
            )  # fmt: skip
        return once(candidate, *args)

    # Qualify first, so that no fault lands on qualification's grading of the
    # same bytes: timezone-boundary B's patch is that task's second patch.
    for toml in sorted(Path("tasks").glob("*/task.toml")):
        qualification.qualify(tasks.load(toml.parent), clone=CLONE, image=image)
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(scripted, "driver", driver)
        patched.setattr(grader, "_grade_once", grade_once)
        study.run(MANIFEST, directory, clone=CLONE, image=image)

    store, out = root / "mlflow", root / "export"
    tracking.log(directory, store)
    [opened] = [
        event
        for event in ledger.read(directory / "ledger.jsonl")
        if event["event"] == "comparison_started"
    ]
    tracking.export(store, "scripted", opened["run_id"], out)
    return Faulted(directory, store, out, driven, graded)


def tries(faulted: Faulted, slot: str) -> list[dict[str, Any]]:
    return [
        event
        for event in ledger.read(faulted.directory / "ledger.jsonl")
        if event["event"] == "attempt_finished" and Slot(**event["slot"]).id == slot
    ]


def test_a_driver_killed_at_the_cap_is_retried_once_with_both_records_kept(
    faulted: Faulted,
) -> None:
    killed, retry = tries(faulted, KILLED)

    assert faulted.driven[KILLED] == 2
    assert killed["stop_reason"] == "infrastructure_failure"
    assert killed["failure"] == "Twinseed killed the driver after 660 seconds"
    assert (killed["record"], killed["verdict"], killed["input_tokens"]) == (
        None,
        None,
        None,
    )
    assert (retry["attempt"], retry["supersedes"]) == (2, killed["run_id"])
    assert retry["verdict"]["outcome"] == "pass"


def test_a_grader_fault_is_regraded_once_and_never_runs_the_agent_again(
    faulted: Faulted, image: GraderImage
) -> None:
    [regraded] = tries(faulted, REGRADED)
    [ungradable] = tries(faulted, UNGRADABLE)

    assert faulted.driven[REGRADED] == faulted.driven[UNGRADABLE] == 1
    assert faulted.graded[(PATCHES / "rounding-rule-a.patch").read_bytes()] == 2
    assert regraded["regraded"] == FAULT
    assert regraded["verdict"]["outcome"] == "pass"
    assert ungradable["regraded"] == FAULT
    assert ungradable["verdict"]["outcome"] == "grader_failure"

    # Resuming the study tries the ungradable slot no more.
    before = (faulted.directory / "ledger.jsonl").read_bytes()
    study.run(MANIFEST, faulted.directory, clone=CLONE, image=image)
    assert (faulted.directory / "ledger.jsonl").read_bytes() == before


def test_a_final_grader_failure_leaves_its_pair_incomplete_everywhere(
    faulted: Faulted,
) -> None:
    [ungradable] = tries(faulted, UNGRADABLE)

    # The ledger: not scored, and its pair has only B.
    assert study.outcomes(faulted.directory)[("rounding-rule", 1)] == {"b": True}
    tallied = report.tally(faulted.directory / "ledger.jsonl")
    assert tallied[ungradable["run_id"]]["pass"] is None
    # MLflow: no pass to count.
    client = MlflowClient(tracking_uri=f"sqlite:///{faulted.store / 'mlflow.db'}")
    experiment = client.get_experiment_by_name("scripted")
    assert experiment is not None
    [run] = client.search_runs(
        [experiment.experiment_id], f"tags.`twinseed.run_id` = '{ungradable['run_id']}'"
    )
    assert run.data.tags["twinseed.scored"] == "false"
    assert "pass" not in run.data.metrics
    # The report: the pair is incomplete and withheld from both totals.
    built = report.build(faulted.export)
    report.reconcile(built, report.tally(faulted.directory / "ledger.jsonl"))
    pairs = {pair.task: pair for pair in built.pairs}
    assert (pairs["rounding-rule"].a, pairs["rounding-rule"].b) == (None, True)
    assert pairs["rounding-rule"].outcome == "incomplete"
    assert built.totals == {"a": (3, 5), "b": (3, 5)}
    # Duplicate-collection A passed only on its retry, so A's first attempts
    # passed in 2 of the 5 counted slots.
    assert (built.measures["a"]["first_passed"], built.measures["a"]["passed"]) == (
        2,
        3,
    )
    # The statistics see the five complete tasks only.
    assert built.pass_test is not None
    assert (built.pass_test.tasks, built.pass_test.nonzero) == (5, 2)


def test_an_incomplete_pair_makes_the_result_inconclusive(faulted: Faulted) -> None:
    built = report.build(faulted.export)

    assert [(pair.task, pair.repetition) for pair in built.incomplete] == [
        ("rounding-rule", 1)
    ]
    html = report.render(built)
    assert "Inconclusive: 1 of 6 pairs is incomplete" in html
    # The withheld pair draws no bar in the task chart, and its scored side
    # says it is not counted.
    row = html.split(">rounding-rule</text>")[1].split("<text")[0]
    assert "#0969da" not in row and "#8250df" not in row
    assert 'pass</span> <span class="muted">(pair withheld)</span>' in html


def test_both_commands_count_complete_pairs_and_say_inconclusive(
    faulted: Faulted, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = str(faulted.directory)

    assert main(["run", str(MANIFEST), "--directory", directory]) == 0
    ran = capsys.readouterr().out
    assert main(["report", directory, "--store", str(faulted.store)]) == 0
    reported = capsys.readouterr().out

    for printed in (ran, reported):
        assert "A passed 3 of 5." in printed and "B passed 3 of 5." in printed
        assert "Inconclusive: 1 of 6 pairs incomplete, and withheld." in printed


def test_the_denominator_audit_lists_every_slot_voided_attempt_and_retry(
    faulted: Faulted,
) -> None:
    built = report.build(faulted.export)

    assert len(built.slots) == 12
    statuses = {f"{s['task']}/{s['variant']}/{s['repetition']}": s for s in built.slots}
    assert statuses[KILLED]["attempts"] == 2
    assert statuses[UNGRADABLE]["scored"] == 0
    assert statuses[UNGRADABLE]["pass"] is None
    voided = {(row["task"], row["variant"], row["attempt"]) for row in built.voided}
    assert voided == {
        ("duplicate-collection", "a", 1),
        ("rounding-rule", "a", 1),
    }
    [rounding] = [row for row in built.voided if row["task"] == "rounding-rule"]
    assert (rounding["input_tokens"], rounding["output_tokens"]) == (10400, 720)
    retried = {(row["task"], row["variant"], row["attempt"]) for row in built.retries}
    assert retried == {
        ("duplicate-collection", "a", 2),
        ("timezone-boundary", "b", 1),
        ("rounding-rule", "a", 1),
    }

    html = report.render(built).split("Denominator audit")[1]
    assert "Twinseed killed the driver after 660 seconds" in html
    assert "grader failure" in html and FAULT in html
    assert "10400 / 720" in html
