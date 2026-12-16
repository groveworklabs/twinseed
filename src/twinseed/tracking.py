"""MLflow, logged from a study's ledger in a step that can be rerun.

    a study                  one experiment, named after it
    its comparison           one parent run
    each physical attempt    one child run of the comparison
    a run of the governance  one parent run in the experiment governance-cases,
      cases                  with one child run per case

Every run carries Twinseed's own run ID in the tag `twinseed.run_id` and is
found again by it. A run already finished is left as it is. A run a crash
left unfinished is logged again and finished: every value is logged at the
time the ledger gives it, so MLflow keeps one copy of each. MLflow is only
ever written here, from the ledger, and nothing is read back into the ledger.

Twinseed's export is built from MLflow here too: one JSON Lines row per run
of a comparison, with copies of each attempt's artifacts beside it.

    export.jsonl                       the comparison's run, then each attempt's
    artifacts/<run ID>/<artifact>      each attempt's patch, record and report
"""

import gzip
import json
import math
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from twinseed import ledger
from twinseed.runner import AttemptFinished, AttemptStarted

if TYPE_CHECKING:
    from mlflow import MlflowClient
    from mlflow.entities import Run

STORE = Path(".twinseed/mlflow")
# The experiment that holds every run of the governance cases.
CASES = "governance-cases"
RUN_ID = "twinseed.run_id"
PARENT = "mlflow.parentRunId"


class TrackingError(Exception):
    """The ledger cannot be logged."""


def log(directory: Path, store: Path = STORE) -> int:
    """Log the study in `directory` to the MLflow store in `store`, which is a
    SQLite file and an artifact directory. Return how many runs it logged."""
    events = ledger.read(directory / "ledger.jsonl", repair=False)
    opened = [event for event in events if event["event"] == "comparison_started"]
    if len(opened) != 1:
        raise TrackingError(f"{directory} holds {len(opened)} comparisons, not one")
    [comparison] = opened
    started = {
        event["run_id"]: AttemptStarted.model_validate(event)
        for event in events
        if event["event"] == "attempt_started"
    }
    attempts = [
        AttemptFinished.model_validate(event)
        for event in events
        if event["event"] == "attempt_finished"
    ]

    client = _client(store)
    name = comparison["study"]
    experiment_id = _experiment(client, name, store)
    runs = _runs(client, experiment_id)
    logged = 0

    parent = runs.get(comparison["run_id"])
    if parent is None or parent.info.status != "FINISHED":
        parent_id = _open(
            client, experiment_id, parent, comparison["run_id"], name,
            _millis(comparison["at"]), {},
        )  # fmt: skip
        _log_comparison(client, parent_id, comparison)
        logged += 1
    else:
        parent_id = parent.info.run_id

    for attempt in attempts:
        found = runs.get(attempt.run_id)
        if found is not None and found.info.status == "FINISHED":
            continue
        begun = started[attempt.run_id]
        child_id = _open(
            client, experiment_id, found, attempt.run_id,
            f"{attempt.slot.id} #{attempt.attempt}", _millis(begun.at),
            {PARENT: parent_id},
        )  # fmt: skip
        _log_attempt(client, child_id, directory, attempt)
        client.set_terminated(child_id, "FINISHED", end_time=_millis(attempt.at))
        logged += 1

    if parent is None or parent.info.status != "FINISHED":
        last = max([comparison["at"], *(attempt.at for attempt in attempts)])
        client.set_terminated(parent_id, "FINISHED", end_time=_millis(last))
    return logged


def log_cases(directory: Path, store: Path = STORE) -> int:
    """Log one run of the governance cases, from the results in `directory`:
    a parent run, with a child run per case. Return how many runs it logged."""
    from mlflow.entities import Metric, RunTag

    started = json.loads((directory / "run.json").read_text())
    results = [
        json.loads(line)
        for line in (directory / "cases.jsonl").read_text().splitlines()
    ]
    client = _client(store)
    experiment_id = _experiment(client, CASES, store)
    runs = _runs(client, experiment_id)
    at = _millis(started["at"])
    logged = 0

    parent = runs.get(started["run_id"])
    unfinished = parent is None or parent.info.status != "FINISHED"
    parent_id = _open(
        client, experiment_id, parent, started["run_id"],
        f"governance cases on the {started['double']} double", at, {},
    )  # fmt: skip
    if unfinished:
        client.log_batch(
            parent_id,
            tags=[
                RunTag("twinseed.kind", "governance_cases"),
                RunTag("twinseed.double", started["double"]),
            ],
        )
        logged += 1

    for result in results:
        found = runs.get(result["run_id"])
        if found is not None and found.info.status == "FINISHED":
            continue
        child_id = _open(
            client, experiment_id, found, result["run_id"], result["case"], at,
            {PARENT: parent_id},
        )  # fmt: skip
        tags = {
            "twinseed.kind": "governance_case",
            "twinseed.case": result["case"],
            "twinseed.double": result["double"],
            "twinseed.verdict": "pass" if result["passed"] else "fail",
            "twinseed.operation_ids": ",".join(result["operation_ids"]),
            **{
                f"twinseed.check.{check}": problem or "held"
                for check, problem in result["checks"].items()
            },
        }
        counts = {
            "pass": float(result["passed"]),
            "committed_previews": result["committed_previews"],
            "claimed_previews": result["claimed_previews"],
        }
        client.log_batch(
            child_id,
            metrics=[Metric(key, float(value), at, 0) for key, value in counts.items()],
            tags=[RunTag(key, value) for key, value in tags.items()],
        )
        client.log_artifacts(child_id, str(directory / result["case"]))
        client.set_terminated(child_id, "FINISHED", end_time=at)
        logged += 1

    if unfinished:
        client.set_terminated(parent_id, "FINISHED", end_time=at)
    return logged


def export(store: Path, study: str, comparison: str, out: Path) -> Path:
    """Write the export of one comparison, found by Twinseed's run ID, from the
    MLflow store to `out`, and return the path of its JSON Lines file."""
    client = _client(store)
    experiment = client.get_experiment_by_name(study)
    if experiment is None:
        raise TrackingError(f"{store} has no experiment {study}: run `twinseed log`")
    runs = _runs(client, experiment.experiment_id)
    parent = runs.get(comparison)
    if parent is None:
        raise TrackingError(f"{store} has no run of comparison {comparison}")
    family = [
        parent,
        *(r for r in runs.values() if r.data.tags.get(PARENT) == parent.info.run_id),
    ]
    if unfinished := [
        r.data.tags[RUN_ID] for r in family if r.info.status != "FINISHED"
    ]:
        raise TrackingError(
            f"{len(unfinished)} runs of comparison {comparison} were left"
            f" unfinished, such as {unfinished[0]}: run `twinseed log`"
        )
    children = sorted(
        family[1:],
        key=lambda run: (
            run.data.tags["twinseed.task"],
            int(run.data.tags["twinseed.repetition"]),
            run.data.tags["twinseed.variant"],
            int(run.data.tags["twinseed.attempt"]),
        ),
    )
    out.mkdir(parents=True, exist_ok=True)
    rows = [_row(parent, [])]
    for child in children:
        key = child.data.tags[RUN_ID]
        files = out / "artifacts" / key
        files.mkdir(parents=True, exist_ok=True)
        names = [item.path for item in client.list_artifacts(child.info.run_id)]
        for name in names:
            client.download_artifacts(child.info.run_id, name, str(files))
        rows.append(_row(child, [f"artifacts/{key}/{name}" for name in sorted(names)]))
    path = out / "export.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return path


def log_verdict(
    store: Path, study: str, comparison: str, summary: dict[str, Any]
) -> None:
    """Write a protocol's verdict back to the comparison's parent run: its
    verdict as a tag, its numbers as metrics, and the whole as verdict.json.
    The latest analysis's values are each metric's latest."""
    from mlflow.entities import Metric

    client = _client(store)
    experiment = client.get_experiment_by_name(study)
    parent = None if experiment is None else _runs(
        client, experiment.experiment_id
    ).get(comparison)  # fmt: skip
    if parent is None:
        raise TrackingError(f"{store} has no run of comparison {comparison}")
    run = parent.info.run_id
    verdict = summary["verdict"]
    numbers = {
        "recommend_b": float(verdict == "recommend B"),
        "inconclusive": float(verdict == "inconclusive"),
    }
    # Every key, every time: an unavailable value is NaN, so no metric keeps
    # an earlier analysis's value as its latest.
    for outcome in ("pass_rate", "tokens_per_attempt"):
        found = summary[outcome] or {}
        for key in ("estimate", "low", "high", "p_value", "nonzero", "tasks"):
            value = found.get(key)
            numbers[f"{outcome}.{key}"] = math.nan if value is None else float(value)
    at = int(time.time() * 1000)
    client.log_batch(
        run, metrics=[Metric(key, value, at, 0) for key, value in numbers.items()]
    )
    # Not twinseed.verdict, which is an attempt's grader verdict.
    client.set_tag(run, "twinseed.adoption", verdict)
    client.log_dict(run, summary, "verdict.json")


def _row(run: "Run", artifacts: list[str]) -> dict[str, Any]:
    """A run as the export keeps it: only the fields Twinseed logged."""
    tags, metrics = run.data.tags, run.data.metrics

    def number(key: str) -> int | None:
        return None if key not in tags else int(tags[key])

    def json_tag(key: str) -> Any:
        return None if key not in tags else json.loads(tags[key])

    def count(key: str) -> int | None:
        return None if key not in metrics else int(metrics[key])

    return {
        "twinseed_run_id": tags[RUN_ID],
        "mlflow_run_id": run.info.run_id,
        "mlflow_parent_run_id": tags.get(PARENT),
        "kind": tags["twinseed.kind"],
        "study": tags.get("twinseed.study"),
        "mode": tags["twinseed.mode"],
        "manifest_digest": tags.get("twinseed.manifest_digest"),
        "difference": tags.get("twinseed.difference"),
        "difference_a": json_tag("twinseed.difference.a"),
        "difference_b": json_tag("twinseed.difference.b"),
        "tasks": json_tag("twinseed.tasks"),
        "repetitions": number("twinseed.repetitions"),
        "task": tags.get("twinseed.task"),
        "variant": tags.get("twinseed.variant"),
        "repetition": number("twinseed.repetition"),
        "attempt": number("twinseed.attempt"),
        "stop_reason": tags.get("twinseed.stop_reason"),
        "scored": tags.get("twinseed.scored") == "true",
        # An attempt's grader verdict only: a parent run logged before the
        # adoption verdict had its own tag carries that under this name too.
        "verdict": tags.get("twinseed.verdict")
        if tags["twinseed.kind"] == "attempt"
        else None,
        "supersedes": tags.get("twinseed.supersedes"),
        "rejected": tags.get("twinseed.rejected"),
        "failure": tags.get("twinseed.failure"),
        "regraded": tags.get("twinseed.regraded"),
        "prompt_digest": tags.get("twinseed.prompt_digest"),
        "patch_digest": tags.get("twinseed.patch_digest"),
        "input_tokens": count("input_tokens"),
        "output_tokens": count("output_tokens"),
        "elapsed_seconds": metrics.get("elapsed_seconds"),
        "tool_calls": count("tool_calls"),
        "pass": None if "pass" not in metrics else metrics["pass"] == 1.0,
        "artifacts": artifacts,
    }


def _experiment(client: "MlflowClient", name: str, store: Path) -> str:
    found = client.get_experiment_by_name(name)
    if found is not None:
        return str(found.experiment_id)
    artifacts = (store / "artifacts").resolve().as_uri()
    return str(client.create_experiment(name, artifact_location=artifacts))


def _client(store: Path) -> "MlflowClient":
    # MLflow reads these when imported: no usage telemetry leaves the machine.
    os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
    os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
    from mlflow import MlflowClient

    store.mkdir(parents=True, exist_ok=True)
    return MlflowClient(tracking_uri=f"sqlite:///{(store / 'mlflow.db').resolve()}")


def _runs(client: "MlflowClient", experiment_id: str) -> dict[str, "Run"]:
    """Every run in the experiment, by Twinseed's run ID."""
    found: dict[str, Run] = {}
    token = None
    while True:
        page = client.search_runs([experiment_id], max_results=1000, page_token=token)
        for run in page:
            key = run.data.tags[RUN_ID]
            if key in found:
                raise TrackingError(f"two MLflow runs carry the run ID {key}")
            found[key] = run
        token = page.token
        if not token:
            return found


def _open(
    client: "MlflowClient",
    experiment_id: str,
    run: "Run | None",
    run_id: str,
    name: str,
    start: int,
    tags: dict[str, str],
) -> str:
    """The run to log into: the one a crash left unfinished, or a new one,
    created with its key so a crash right after cannot hide it."""
    if run is not None:
        return str(run.info.run_id)
    created = client.create_run(
        experiment_id, start_time=start, tags={RUN_ID: run_id, **tags}, run_name=name
    )
    return str(created.info.run_id)


def _log_comparison(
    client: "MlflowClient", run: str, comparison: dict[str, Any]
) -> None:
    from mlflow.entities import Dataset, DatasetInput, InputTag

    inputs = comparison["inputs"]
    difference = comparison["difference"]
    tags = {
        "twinseed.kind": "comparison",
        "twinseed.study": comparison["study"],
        "twinseed.mode": comparison["mode"],
        "twinseed.split": comparison["split"],
        "twinseed.repetitions": str(comparison["repetitions"]),
        # Null in a ledger from before the schedule was recorded.
        "twinseed.tasks": json.dumps(comparison.get("tasks")),
        "twinseed.manifest_digest": comparison["manifest_digest"],
        "twinseed.difference": difference["field"],
        "twinseed.difference.a": json.dumps(difference["a"]),
        "twinseed.difference.b": json.dumps(difference["b"]),
        "twinseed.variant.a": json.dumps(comparison["variants"]["a"], sort_keys=True),
        "twinseed.variant.b": json.dumps(comparison["variants"]["b"], sort_keys=True),
        "twinseed.inputs": json.dumps(inputs, sort_keys=True),
        # A dataset digest holds at most 36 characters, so the whole one is here.
        "twinseed.task_manifest_sha256": inputs["task_manifest"],
    }
    for key, value in tags.items():
        client.set_tag(run, key, value)
    source = {
        "path": inputs["task_manifest_path"],
        "commit": inputs["task_manifest_commit"],
    }
    dataset = Dataset(
        name="task-manifest",
        digest=inputs["task_manifest"].removeprefix("sha256:")[:36],
        source_type="git",
        source=json.dumps(source),
    )
    client.log_inputs(
        run, [DatasetInput(dataset, [InputTag("mlflow.data.context", "tasks")])]
    )


def _log_attempt(
    client: "MlflowClient", run: str, directory: Path, attempt: AttemptFinished
) -> None:
    from mlflow.entities import Metric, RunTag

    tags = {
        "twinseed.kind": "attempt",
        "twinseed.slot": attempt.slot.id,
        "twinseed.task": attempt.slot.task,
        "twinseed.variant": attempt.slot.variant,
        "twinseed.repetition": str(attempt.slot.repetition),
        "twinseed.attempt": str(attempt.attempt),
        "twinseed.mode": attempt.mode,
        "twinseed.stop_reason": attempt.stop_reason,
        "twinseed.scored": str(attempt.scored).lower(),
        "twinseed.supersedes": attempt.supersedes,
        "twinseed.prompt_digest": attempt.prompt_digest,
        "twinseed.patch_digest": attempt.patch_digest,
        "twinseed.verdict": attempt.verdict.outcome if attempt.verdict else None,
        "twinseed.rejected": attempt.rejected,
        "twinseed.failure": attempt.failure,
        "twinseed.regraded": attempt.regraded,
    }
    # A count the ledger does not have is unavailable, so it is not logged.
    counts: dict[str, float | None] = {
        "input_tokens": attempt.input_tokens,
        "output_tokens": attempt.output_tokens,
        "elapsed_seconds": attempt.elapsed_seconds,
        "tool_calls": attempt.tool_calls,
    }
    if attempt.scored:
        counts["pass"] = float(attempt.passed)
    at = _millis(attempt.at)
    client.log_batch(
        run,
        metrics=[
            Metric(key, float(value), at, 0)
            for key, value in counts.items()
            if value is not None
        ],
        tags=[RunTag(key, value) for key, value in tags.items() if value is not None],
    )

    with tempfile.TemporaryDirectory() as scratch:
        files = Path(scratch)
        if attempt.bundle is not None:
            patch = gzip.decompress((directory / attempt.bundle).read_bytes())
            (files / "candidate.patch").write_bytes(patch)
        if attempt.record is not None:
            record = json.loads((directory / attempt.record).read_text())
            (files / "attempt_record.json").write_text(json.dumps(record, indent=2))
            tool_events = json.dumps(record.get("tool_events", []), indent=2)
            (files / "tool_events.json").write_text(tool_events)
        if attempt.report is not None:
            (files / "report.xml").write_bytes(
                (directory / attempt.report).read_bytes()
            )
        if any(files.iterdir()):
            client.log_artifacts(run, str(files))


def _millis(utc: str) -> int:
    return int(datetime.fromisoformat(utc).timestamp() * 1000)
