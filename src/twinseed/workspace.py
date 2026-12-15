"""A fresh workspace per attempt, built from the pinned application.

An attempt directory holds three things:

- `workspace/`: the agent's checkout, an export of `app/` with the task's start
  patch committed as the base of a new Git repository;
- `cache/`: the container's caches and home;
- `base.git`: Twinseed's private copy of the base, never mounted. The candidate
  patch is read through it, so Git never reads the workspace's own `.git`,
  whose config and hooks the agent can rewrite.
"""

import os
import subprocess
import tarfile
import tempfile
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from twinseed import parcel_desk


@dataclass(frozen=True)
class Limits:
    """The container limits, recorded with every attempt."""

    cpus: float
    memory_mib: int
    pids: int


@dataclass(frozen=True)
class Workspace:
    attempt: Path
    base: str
    image: str
    limits: Limits

    @property
    def path(self) -> Path:
        return self.attempt / "workspace"

    @property
    def cache(self) -> Path:
        return self.attempt / "cache"

    def run(
        self, command: Sequence[str], timeout: float
    ) -> subprocess.CompletedProcess[bytes]:
        """Run `command` in a new container that sees only this attempt."""
        name = f"twinseed-{uuid.uuid4().hex}"
        try:
            return subprocess.run(
                ["docker", "run", "--rm", "--name", name, "--network", "none",
                 "--cpus", str(self.limits.cpus),
                 "--memory", f"{self.limits.memory_mib}m",
                 "--memory-swap", f"{self.limits.memory_mib}m",
                 "--pids-limit", str(self.limits.pids),
                 "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                 "--user", f"{os.getuid()}:{os.getgid()}",
                 "--volume", f"{self.path}:/workspace", "--workdir", "/workspace",
                 "--volume", f"{self.cache}:/cache", "--env", "HOME=/cache",
                 "--env", "XDG_CACHE_HOME=/cache",
                 "--env", "PYTHONPYCACHEPREFIX=/cache/pycache",
                 self.image, *command],
                capture_output=True, timeout=timeout,
            )  # fmt: skip
        finally:
            # --rm removes it when it exits; this removes it on a timeout too.
            subprocess.run(
                ["docker", "rm", "--force", name], capture_output=True, timeout=60
            )

    def candidate_patch(self) -> bytes:
        """The diff from the base to the workspace as it stands, new files included."""
        with tempfile.TemporaryDirectory() as scratch:
            index = {"GIT_INDEX_FILE": str(Path(scratch) / "index")}
            tree = ("--git-dir", self.attempt / "base.git", "--work-tree", self.path)
            _git(*tree, "read-tree", self.base, env=index)
            _git(*tree, "add", "--all", env=index)
            return _git(
                *tree, "diff", "--cached", "--binary", "--no-ext-diff",
                "--no-textconv", self.base, env=index,
            )  # fmt: skip


def build(
    attempt: Path, start_patch: bytes, clone: Path, image: str, limits: Limits
) -> Workspace:
    """Build a new attempt directory; it must not exist yet."""
    parcel_desk.verify(clone)
    clone, attempt = clone.resolve(), attempt.resolve()
    if attempt.is_relative_to(clone) or clone.is_relative_to(attempt):
        raise ValueError(f"{attempt} and the parcel-desk clone must not nest")
    attempt.mkdir(parents=True)  # FileExistsError: attempts never share a path
    workspace = attempt / "workspace"
    workspace.mkdir()
    (attempt / "cache").mkdir()

    archive = attempt / "app.tar"
    _git("-C", clone, "archive", "--output", archive, f"{parcel_desk.COMMIT}:app")
    with tarfile.open(archive) as tar:
        tar.extractall(workspace, filter="data")
    archive.unlink()

    # Init first, so the patch applies at the workspace's root even when the
    # attempt directory sits inside another repository.
    _git("-C", workspace, "init", "--quiet", "--initial-branch", "main")
    if start_patch:
        _git("-C", workspace, "apply", "-", stdin=start_patch)
    _git("-C", workspace, "add", "--all")
    _git("-C", workspace, "commit", "--quiet", "--message", "Base")
    _git("clone", "--quiet", "--bare", "--no-local", workspace, attempt / "base.git")
    base = _git("-C", workspace, "rev-parse", "HEAD").decode().strip()
    return Workspace(attempt, base, image, limits)


def _git(
    *args: str | Path, stdin: bytes = b"", env: dict[str, str] | None = None
) -> bytes:
    # No system, global or inherited Git settings, so nothing outside Twinseed
    # changes what Git does here.
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    result = subprocess.run(
        ["git", *map(str, args)],
        input=stdin, capture_output=True, timeout=300,
        env={
            **clean, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Twinseed", "GIT_AUTHOR_EMAIL": "twinseed@invalid",
            "GIT_COMMITTER_NAME": "Twinseed", "GIT_COMMITTER_EMAIL": "twinseed@invalid",
            **(env or {}),
        },
    )  # fmt: skip
    if result.returncode != 0:
        raise RuntimeError(f"git {args[0]} failed: {result.stderr.decode().strip()}")
    return result.stdout
