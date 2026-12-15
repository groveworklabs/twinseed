"""Twinseed's own clone of parcel-desk, pinned to one tag and the commit it names."""

import os
import subprocess
from pathlib import Path

URL = "https://github.com/groveworklabs/parcel-desk.git"
# The one record of the pin. A tag can move and a commit cannot, so both are
# kept and the clone must match the commit. Moving them reruns qualification.
TAG = "v0.1.0"
COMMIT = "135e4a7249c28c22dc069b33a24c7c17b25306c6"


class PinError(Exception):
    """The clone is missing, at another commit or changed locally."""


def clone_path() -> Path:
    return Path(os.environ.get("TWINSEED_PARCEL_DESK_CLONE") or ".parcel-desk")


def fetch(path: Path) -> None:
    """Clone the pinned tag into `path` unless it is there, then verify it."""
    if not path.exists():
        _git("clone", "--quiet", "--depth", "1", "--branch", TAG, URL, str(path))
    verify(path)


def verify(path: Path) -> None:
    """Fail unless `path` is a clean checkout of the pinned commit."""
    if not path.is_dir():
        raise PinError(f"{path} does not exist: run `twinseed parcel-desk`")
    head = _git("-C", str(path), "rev-parse", "HEAD")
    if head != COMMIT:
        raise PinError(f"{path} is at {head}, not {TAG} ({COMMIT})")
    if changes := _git("-C", str(path), "status", "--porcelain"):
        raise PinError(f"{path} differs from {TAG}:\n{changes}")


def _git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True, timeout=300)
    if result.returncode != 0:
        raise PinError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip()
