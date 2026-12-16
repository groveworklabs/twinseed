"""The archive: the sanitised ledger and the export, published together, and
the report rebuilt from them with no model, network or tracking server."""

import io
import json
import socket
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

import pytest
from test_tracking import study

from twinseed import archive, ledger, parcel_desk, protocol, tracking
from twinseed.__main__ import main
from twinseed.archive import ArchiveError

CLONE = parcel_desk.clone_path()
PROTOCOL = Path("studies/scripted/protocol.toml")
TOKEN = "ghp_" + "a1B2" * 9


def logged(tmp_path: Path, change: Any = None) -> tuple[Path, Path]:
    """The test study, changed by `change(directory)` before it is logged: its
    directory and its MLflow store."""
    directory, store = tmp_path / "study", tmp_path / "mlflow"
    study(directory)
    if change is not None:
        change(directory)
    tracking.log(directory, store)
    return directory, store


def finished(directory: Path) -> list[dict[str, Any]]:
    return [
        event
        for event in ledger.read(directory / "ledger.jsonl")
        if event["event"] == "attempt_finished"
    ]


def rewrite(directory: Path, edit: Any) -> None:
    """Edit the ledger's events in place, as a test of what an archive keeps."""
    log = directory / "ledger.jsonl"
    events = [edit(event) for event in ledger.read(log)]
    log.write_text("".join(json.dumps(event) + "\n" for event in events))


def lost(failure: str) -> Any:
    """A change to an event: the attempt lost to the infrastructure gets
    `failure` as its reason."""

    def change(event: dict[str, Any]) -> dict[str, Any]:
        lost = event.get("stop_reason") == "infrastructure_failure"
        return event | {"failure": failure} if lost else event

    return change


def members(path: Path) -> dict[str, bytes]:
    with tarfile.open(path) as tar:
        return {
            member.name: tar.extractfile(member).read()  # type: ignore[union-attr]
            for member in tar.getmembers()
            if member.isfile()
        }


def test_the_archive_holds_the_sanitised_ledger_and_the_export(
    tmp_path: Path,
) -> None:
    def plant(directory: Path) -> None:
        # A record that carries a model's reasoning, and a reason that names a
        # path in the home directory.
        [passed, *_] = finished(directory)
        path = directory / passed["record"]
        record = json.loads(path.read_text())
        record["reasoning"] = "first I will read the tests"
        record["tool_events"][0]["thinking"] = "maybe the queue is empty"
        path.write_text(json.dumps(record))
        rewrite(directory, lost(f"lost at {Path.home()}/work/scratch"))

    directory, store = logged(tmp_path, plant)

    written = archive.write(directory, store=store, clone=CLONE, protocol=PROTOCOL)

    assert written == directory / "scripted-archive.tar.gz"
    # No member names the account that wrote it.
    with tarfile.open(written) as tar:
        for member in tar.getmembers():
            assert (member.uname, member.gname, member.uid, member.gid) == (
                "",
                "",
                0,
                0,
            )
    files = members(written)
    assert {"scripted/ledger.jsonl", "scripted/export/export.jsonl"} <= files.keys()
    assert files["scripted/protocol.toml"] == PROTOCOL.read_bytes()
    # Stable IDs: every attempt in the ledger is a row of the export.
    rows = [
        json.loads(line) for line in files["scripted/export/export.jsonl"].splitlines()
    ]
    assert {row["twinseed_run_id"] for row in rows[1:]} == {
        event["run_id"] for event in finished(directory)
    }
    text = b"".join(files.values()).decode()
    assert "reasoning" not in text and "thinking" not in text
    assert str(Path.home()) not in text and "~/work/scratch" in text
    unpacked = tmp_path / "unpacked"
    with tarfile.open(written) as tar:
        tar.extractall(unpacked, filter="data")
    assert archive.check(unpacked) == []


@pytest.mark.parametrize(
    ("planted", "problem"),
    [
        (f"the adapter printed GITHUB_TOKEN={TOKEN}", "a credential"),
        ("-----BEGIN OPENSSH PRIVATE KEY-----", "a credential"),
    ],
)
def test_an_archive_with_a_credential_is_refused(
    tmp_path: Path, planted: str, problem: str
) -> None:
    def plant(directory: Path) -> None:
        rewrite(directory, lost(planted))

    directory, store = logged(tmp_path, plant)

    with pytest.raises(ArchiveError, match=problem):
        archive.write(directory, store=store, clone=CLONE)
    assert not (directory / "scripted-archive.tar.gz").exists()


def test_the_check_finds_reasoning_credentials_and_home_paths(tmp_path: Path) -> None:
    (tmp_path / "a.json").write_text(json.dumps({"steps": [{"reasoning": "x"}]}))
    (tmp_path / "b.txt").write_text(f"key AKIA{'A' * 16} at {Path.home()}\n")

    found = archive.check(tmp_path)

    assert any("a.json" in p and "reasoning" in p for p in found)
    assert any("b.txt" in p and "credential" in p for p in found)
    assert any("b.txt" in p and "home directory" in p for p in found)


def test_the_report_rebuilds_from_the_archive_with_the_network_off(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    directory, store = logged(tmp_path)
    written = archive.write(directory, store=store, clone=CLONE, protocol=PROTOCOL)

    def offline(*args: Any, **kwargs: Any) -> Any:
        raise OSError("the network is off")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "create_connection", offline)
    out = tmp_path / "rebuilt"

    assert main(["rebuild", str(written), "--out", str(out)]) == 0

    printed = capsys.readouterr().out
    assert "A passed 1 of 1." in printed and "B passed 0 of 1." in printed
    assert "Verdict: inconclusive." in printed
    html = (out / "scripted" / "export" / "report.html").read_text()
    assert "<strong>Verdict: inconclusive</strong>" in html


def test_a_rebuild_fails_when_the_export_and_the_ledger_disagree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, store = logged(tmp_path)
    written = archive.write(directory, store=store, clone=CLONE)
    files = members(written)
    rows = [
        json.loads(line) for line in files["scripted/export/export.jsonl"].splitlines()
    ]
    [passed] = [row for row in rows if row["pass"] is True]
    passed["pass"] = False
    files["scripted/export/export.jsonl"] = "".join(
        json.dumps(row) + "\n" for row in rows
    ).encode()
    tampered = tmp_path / "tampered.tar.gz"
    with tarfile.open(tampered, "w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))

    assert main(["rebuild", str(tampered), "--out", str(tmp_path / "out")]) == 1

    assert "disagrees with the ledger" in capsys.readouterr().err
    assert not list((tmp_path / "out").rglob("report.html"))


def test_a_home_directory_of_root_leaves_the_archive_whole(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory, store = logged(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: Path("/"))

    written = archive.write(directory, store=store, clone=CLONE)

    files = members(written)
    # Every / is still a /: no path was rewritten as if it were the home.
    assert b"twinseed-ledger/v1" in files["scripted/ledger.jsonl"]
    assert b"~" not in files["scripted/ledger.jsonl"]
    assert main(["rebuild", str(written), "--out", str(tmp_path / "rebuilt")]) == 0


def test_an_empty_protocol_is_refused_everywhere(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, store = logged(tmp_path)
    empty = tmp_path / "protocol.toml"
    empty.write_text("")

    assert main(["report", str(directory), "--store", str(store),
                 "--protocol", str(empty)]) == 1  # fmt: skip
    assert "the protocol is not valid" in capsys.readouterr().err
    with pytest.raises(protocol.ProtocolError):
        archive.write(directory, store=store, clone=CLONE, protocol=empty)
    assert not (directory / "scripted-archive.tar.gz").exists()


def test_a_rebuild_into_a_directory_in_use_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory, store = logged(tmp_path)
    written = archive.write(directory, store=store, clone=CLONE)
    used = tmp_path / "used"
    used.mkdir()
    (used / "protocol.toml").write_text(PROTOCOL.read_text())

    assert main(["rebuild", str(written), "--out", str(used)]) == 1

    assert "is not empty" in capsys.readouterr().err


def test_an_ordinary_hyphenated_name_is_not_a_credential(tmp_path: Path) -> None:
    (tmp_path / "names.txt").write_text(
        "task-pickup-deadline-for-returns risk-of-a-double-collection-at-close\n"
    )
    (tmp_path / "key.txt").write_text("key: sk-" + "Ab3" * 8 + "\n")

    assert archive.check(tmp_path) == ["a credential in key.txt"]


def test_rebuild_needs_nothing_only_posix_systems_have(tmp_path: Path) -> None:
    directory, store = logged(tmp_path)
    written = archive.write(directory, store=store, clone=CLONE)
    without = "; ".join(
        f"sys.modules[{name!r}] = None"
        for name in ("fcntl", "pwd", "grp", "termios", "resource")
    )

    rebuilt = subprocess.run(
        [sys.executable, "-c",
         f"import sys; {without}; from twinseed.__main__ import main;"
         f" sys.exit(main(['rebuild', {str(written)!r}, '--out',"
         f" {str(tmp_path / 'rebuilt')!r}]))"],
        capture_output=True, text=True, timeout=120,
    )  # fmt: skip

    assert rebuilt.returncode == 0, rebuilt.stderr
