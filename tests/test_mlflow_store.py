"""mlflow-skinny logs a run to a local SQLite store and reads it back."""

from pathlib import Path

import mlflow
import pytest


def test_one_run_round_trips_through_sqlite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MLFLOW_TRACKING_URI", f"sqlite:///{tmp_path / 'mlflow.db'}")
    artifacts = tmp_path / "artifacts"
    experiment_id = mlflow.create_experiment(
        "scaffold", artifact_location=artifacts.as_uri()
    )
    with mlflow.start_run(experiment_id=experiment_id) as run:
        mlflow.set_tag("twinseed.run_id", "run-1")
        mlflow.log_metric("pass", 1.0)
        mlflow.log_text("report", "grader/report.txt")

    # The skinny package has no pandas, so only the list form works.
    runs = mlflow.search_runs(experiment_ids=[experiment_id], output_format="list")

    assert [r.info.run_id for r in runs] == [run.info.run_id]
    assert runs[0].data.tags["twinseed.run_id"] == "run-1"
    assert runs[0].data.metrics == {"pass": 1.0}
    report = artifacts / run.info.run_id / "artifacts" / "grader" / "report.txt"
    assert report.read_text() == "report"
