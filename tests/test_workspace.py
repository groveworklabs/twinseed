"""Each attempt gets a fresh workspace of the pinned app and its own containers."""

import shutil
import subprocess
from pathlib import Path

import pytest
from test_docker_smoke import IMAGE

from twinseed import parcel_desk
from twinseed.workspace import Limits, Workspace, build

CLONE = parcel_desk.clone_path()
LIMITS = Limits(cpus=1.0, memory_mib=128, pids=64)
START_PATCH = b"""\
diff --git a/start.txt b/start.txt
new file mode 100644
--- /dev/null
+++ b/start.txt
@@ -0,0 +1 @@
+start
"""


def new(attempt: Path) -> Workspace:
    return build(attempt, START_PATCH, CLONE, IMAGE, LIMITS)


def files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and ".git" not in path.relative_to(root).parts
    }


def test_the_workspace_holds_only_the_pinned_app_and_the_start_patch(
    tmp_path: Path,
) -> None:
    workspace = new(tmp_path / "a")

    app = subprocess.run(
        ["git", "-C", CLONE, "ls-tree", "-r", "--name-only",
         f"{parcel_desk.COMMIT}:app"],
        capture_output=True, text=True, timeout=60, check=True,
    ).stdout.split()  # fmt: skip
    assert sorted(files(workspace.path)) == sorted([*app, "start.txt"])
    # parcel-desk's own evaluator-only files: its checks and reference patch.
    evaluator_only = {
        content for content in files(CLONE / "fixtures").values() if content.strip()
    }
    assert evaluator_only
    assert not evaluator_only & set(files(workspace.path).values())
    assert workspace.candidate_patch() == b""


def test_the_candidate_patch_is_the_diff_from_the_base(tmp_path: Path) -> None:
    workspace = new(tmp_path / "a")
    (workspace.path / "start.txt").unlink()
    with (workspace.path / "pyproject.toml").open("a") as pyproject:
        pyproject.write("# changed\n")
    (workspace.path / "src" / "new.py").write_text("NEW = 1\n")

    patch = workspace.candidate_patch()

    replay = new(tmp_path / "b")
    subprocess.run(
        ["git", "-C", replay.path, "apply", "-"],
        input=patch, capture_output=True, timeout=60, check=True,
    )  # fmt: skip
    assert files(replay.path) == files(workspace.path)


def test_the_patch_never_reads_the_workspaces_own_git(tmp_path: Path) -> None:
    workspace = new(tmp_path / "a")
    marker = tmp_path / "ran"
    with (workspace.path / ".git" / "config").open("a") as config:
        config.write(
            f'[core]\n\tfsmonitor = "touch {marker}"\n'
            f'[filter "planted"]\n\tclean = "touch {marker}"\n'
        )
    (workspace.path / ".gitattributes").write_text("* filter=planted\n")

    assert b"+* filter=planted" in workspace.candidate_patch()
    assert not marker.exists()

    shutil.rmtree(workspace.path / ".git")
    assert b"+* filter=planted" in workspace.candidate_patch()


def test_commands_run_with_no_network_and_the_recorded_limits(
    tmp_path: Path,
) -> None:
    workspace = new(tmp_path / "a")

    result = workspace.run(
        ["sh", "-c",
         "ip -o link show up | cut -d: -f2; ip route; ip -6 route; cd /sys/fs/cgroup;"
         " cat memory.max memory.swap.max cpu.max pids.max"],
        timeout=120,
    )  # fmt: skip

    assert result.returncode == 0, result.stderr
    # Only loopback is up and there is no route, then the limits as recorded.
    assert result.stdout.decode().split() == [
        "lo",
        str(workspace.limits.memory_mib * 1024 * 1024),
        "0",
        f"{int(workspace.limits.cpus * 100000)}", "100000",
        str(workspace.limits.pids),
    ]  # fmt: skip


def test_two_attempts_never_share_a_writable_path(tmp_path: Path) -> None:
    a, b = new(tmp_path / "a"), new(tmp_path / "b")

    wrote = a.run(["sh", "-c", "echo a | tee /workspace/w /cache/c /tmp/t"], 120)
    assert wrote.returncode == 0, wrote.stderr
    assert (a.path / "w").read_text() == (a.cache / "c").read_text() == "a\n"

    # Not in the other attempt, and not in a later container of the same one.
    unseen = "test ! -e /workspace/w && test ! -e /cache/c && test ! -e /tmp/t"
    assert b.run(["sh", "-c", unseen], 120).returncode == 0
    assert a.run(["test", "!", "-e", "/tmp/t"], 120).returncode == 0
    with pytest.raises(FileExistsError):
        new(tmp_path / "a")


def test_an_attempt_never_sits_inside_the_clone() -> None:
    with pytest.raises(ValueError, match="must not nest"):
        new(CLONE / "attempt")
