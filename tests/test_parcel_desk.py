"""The parcel-desk clone must be a clean checkout of the pinned commit."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from twinseed import parcel_desk


def make_repo(path: Path) -> str:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@t",
             "-c", "commit.gpgsign=false", *args],
            capture_output=True, text=True, timeout=60, check=True,
        ).stdout.strip()  # fmt: skip

    path.mkdir()
    git("init", "--quiet")
    (path / "README.md").write_text("not parcel-desk\n")
    git("add", "README.md")
    git("commit", "--quiet", "-m", "other")
    return git("rev-parse", "HEAD")


def test_a_clone_at_another_commit_stops_the_command(tmp_path: Path) -> None:
    other = tmp_path / "other"
    head = make_repo(other)
    script = Path(sys.executable).with_name("twinseed")
    result = subprocess.run(
        [script, "parcel-desk"],
        env={**os.environ, "TWINSEED_PARCEL_DESK_CLONE": str(other)},
        capture_output=True, text=True, timeout=60,
    )  # fmt: skip

    assert result.returncode == 1
    assert result.stderr == (
        f"twinseed: {other} is at {head}, not v0.1.0 ({parcel_desk.COMMIT})\n"
    )


def test_a_changed_clone_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clone = tmp_path / "clone"
    monkeypatch.setattr(parcel_desk, "COMMIT", make_repo(clone))
    parcel_desk.verify(clone)

    (clone / "README.md").write_text("changed\n")
    with pytest.raises(parcel_desk.PinError, match="differs from v0.1.0"):
        parcel_desk.verify(clone)


def test_a_missing_clone_fails(tmp_path: Path) -> None:
    with pytest.raises(parcel_desk.PinError, match="does not exist"):
        parcel_desk.verify(tmp_path / "missing")
