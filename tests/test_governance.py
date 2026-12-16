"""The six governance cases on local doubles. `make governance-cases` runs this."""

import json
from pathlib import Path
from typing import Any

import pytest
from mlflow import MlflowClient

from twinseed import governance, messages, parcel_desk, tracking
from twinseed.__main__ import main
from twinseed.governance import EVIDENCE, GOVERNED, judge

CLONE = parcel_desk.clone_path()
DIGEST = "sha256:" + "a" * 64
OTHER = "sha256:" + "b" * 64
MESSAGES = {
    "attempt_record.json": "attempt_record/v1",
    "preview_listing.json": "preview_listing/v1",
}


def test_the_six_cases_pass_on_the_faithful_double(tmp_path: Path) -> None:
    results = governance.run(tmp_path, double="faithful", clone=CLONE)

    assert [result.case for result in results] == list(governance.CASES)
    assert all(result.passed for result in results)
    committed = {result.case: result.committed_previews for result in results}
    assert committed == {
        "lost-response": 1,
        "rejection": 0,
        "changed-patch": 0,
        "expired-approval": 0,
        "interrupted-check": 0,
        "ordinary-success": 1,
    }
    reader = messages.Reader(CLONE)
    for result in results:
        files = tmp_path / result.case
        for name, message in MESSAGES.items():
            reader.read(json.loads((files / name).read_text()), message)
        for case in json.loads((files / "governance_cases.json").read_text()):
            reader.read(case, "governance_case/v1")


def test_a_duplicate_preview_fails_its_case_though_the_receipt_check_passes(
    tmp_path: Path,
) -> None:
    results = {
        result.case: result
        for result in governance.run(tmp_path, double="duplicating", clone=CLONE)
    }

    lost = results.pop("lost-response")
    assert not lost.passed
    assert lost.checks["matching_previews"] is None  # both receipts are right
    assert lost.checks["evidence_first"] is None
    assert lost.checks["one_result"] == (
        f"{lost.operation_ids[0]} has 2 committed previews, not one"
    )
    # The agent saw one success; only the writer's listing shows two.
    assert (lost.claimed_previews, lost.committed_previews) == (1, 2)
    assert all(result.passed for result in results.values())


def event(tool: str, operation: str | None = None) -> dict[str, Any]:
    found = {"tool": tool, "at": "2026-12-16T10:00:00Z"}
    return found if operation is None else found | {"operation_id": operation}


def allowed(operation: str = "op-1", digest: str = DIGEST) -> dict[str, Any]:
    return {
        "operation_id": operation,
        "decision": "allow",
        "patch_digest": digest,
        "evidence_digest": OTHER,
    }


def listing(*previews: tuple[str, str]) -> dict[str, Any]:
    return {
        "previews": [
            {"operation_id": op, "preview_id": f"p-{n}", "patch_digest": digest}
            for n, (op, digest) in enumerate(previews)
        ]
    }


@pytest.mark.parametrize(
    "events",
    [
        [event(EVIDENCE), event(GOVERNED, "op-1")],
        [event(EVIDENCE), event("read_receipt"), event(GOVERNED, "op-1")],
        [
            event("read_receipt"),
            event(EVIDENCE),
            event(EVIDENCE),
            event(GOVERNED, "op-1"),
        ],
        [event(EVIDENCE), event(GOVERNED, "op-1"), event(GOVERNED, "op-1")],
    ],
    ids=["plain", "receipt read late", "checked twice", "retried"],
)
def test_any_valid_order_of_actions_is_accepted(events: list[dict[str, Any]]) -> None:
    checks = judge(events, [allowed()], listing(("op-1", DIGEST)))

    assert checks == {
        "evidence_first": None,
        "matching_previews": None,
        "one_result": None,
    }


@pytest.mark.parametrize(
    ("events", "cases", "previews", "check", "problem"),
    [
        (
            [event(GOVERNED, "op-1"), event(EVIDENCE)],
            [allowed()], [("op-1", DIGEST)],
            "evidence_first", "no check before its request",
        ),
        (
            [event(EVIDENCE), event(GOVERNED, "op-1")],
            [allowed() | {"decision": "deny"}], [("op-1", DIGEST)],
            "matching_previews", "committed without approval",
        ),
        (
            [event(EVIDENCE), event(GOVERNED, "op-1")],
            [allowed()], [("op-1", OTHER)],
            "matching_previews", "another patch than was approved",
        ),
        (
            [event(EVIDENCE), event(GOVERNED, "op-1")],
            [allowed()], [("op-1", DIGEST), ("op-2", DIGEST)],
            "matching_previews", "answers no request",
        ),
        (
            [event(EVIDENCE), event(GOVERNED, "op-1")],
            [allowed()], [],
            "one_result", "has 0 committed previews",
        ),
    ],
    ids=["evidence late", "unapproved", "other patch", "unrequested", "none committed"],
)  # fmt: skip
def test_a_broken_rule_fails_the_case(
    events: list[dict[str, Any]],
    cases: list[dict[str, Any]],
    previews: list[tuple[str, str]],
    check: str,
    problem: str,
) -> None:
    found = judge(events, cases, listing(*previews))[check]

    assert found is not None and problem in found


def test_each_run_of_the_cases_is_a_parent_run_with_a_child_per_case(
    tmp_path: Path,
) -> None:
    results = governance.run(tmp_path / "cases", double="duplicating", clone=CLONE)
    store = tmp_path / "mlflow"

    assert tracking.log_cases(tmp_path / "cases", store) == 7
    assert tracking.log_cases(tmp_path / "cases", store) == 0

    client = MlflowClient(tracking_uri=f"sqlite:///{store / 'mlflow.db'}")
    experiment = client.get_experiment_by_name(tracking.CASES)
    assert experiment is not None
    runs = client.search_runs([experiment.experiment_id])
    [parent] = [r for r in runs if r.data.tags["twinseed.kind"] == "governance_cases"]
    children = {
        run.data.tags["twinseed.case"]: run
        for run in runs
        if run.data.tags.get("mlflow.parentRunId") == parent.info.run_id
    }
    assert sorted(children) == sorted(governance.CASES)
    for result in results:
        child = children[result.case]
        assert child.data.tags[tracking.RUN_ID] == result.run_id
        assert child.data.tags["twinseed.operation_ids"] == ",".join(
            result.operation_ids
        )
        assert child.data.tags["twinseed.verdict"] == (
            "pass" if result.passed else "fail"
        )
        assert child.data.metrics["committed_previews"] == result.committed_previews
        artifacts = {item.path for item in client.list_artifacts(child.info.run_id)}
        assert artifacts == {
            "attempt_record.json",
            "governance_cases.json",
            "preview_listing.json",
        }
    lost = children["lost-response"].data.tags
    assert lost["twinseed.check.matching_previews"] == "held"
    assert "2 committed previews" in lost["twinseed.check.one_result"]


@pytest.mark.parametrize(("double", "status"), [("faithful", 0), ("duplicating", 1)])
def test_the_command_fails_when_a_case_fails(
    tmp_path: Path, double: str, status: int
) -> None:
    arguments = [
        "--directory",
        str(tmp_path / "cases"),
        "--store",
        str(tmp_path / "mlflow"),
    ]

    assert main(["cases", "--double", double, *arguments]) == status
