import os

# MLflow starts its usage telemetry when imported, before pytest marks a test
# as running, so it is switched off here, ahead of every import that could
# reach it.
os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"

import pytest  # noqa: E402

from twinseed import parcel_desk  # noqa: E402
from twinseed.grader import GraderImage, build_image  # noqa: E402


@pytest.fixture(scope="session")
def image() -> GraderImage:
    """The grader image for the pinned tag, built once per test run."""
    return build_image(parcel_desk.clone_path())
