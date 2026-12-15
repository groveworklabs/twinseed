import os

# MLflow starts its usage telemetry when imported, before pytest marks a test
# as running, so it is switched off here, ahead of every test module.
os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
