"""The archive: a study's sanitised ledger and its export, published together,
from which the report rebuilds with no model, network or tracking server.

    <study>/ledger.jsonl                the ledger, sanitised
    <study>/export/export.jsonl         the export, with Twinseed's and MLflow's
                                        run IDs
    <study>/export/artifacts/<run ID>/  each attempt's patch, record, tool
                                        events and grader report
    <study>/protocol.toml               the protocol whose rule gives the
                                        verdict, when there is one

Sanitising keeps of each attempt record only the fields the pinned schema
defines, so nothing else a harness adds, such as a model's reasoning, is
published, and writes the home directory as `~`. The archive is then checked,
and refused, if any file still holds a credential, a reasoning field or a
home-directory path.
"""

import json
import re
import shutil
import tarfile
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from twinseed import ledger, messages, protocol, report, tracking
from twinseed.protocol import analyse

# shortcut: the common token shapes only; add a shape when a new kind of
# credential can reach a study.
# Each shape must start a word, so `task-pickup-…` is not an `sk-` key.
CREDENTIAL = re.compile(
    r"(?<![\w-])(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[\w-]{20,}"
    r"|AKIA[0-9A-Z]{16}|xox[abposr]-[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)
REASONING = {"reasoning", "reasoning_content", "thinking"}


class ArchiveError(Exception):
    """The archive would publish what it must not."""


def write(
    directory: Path,
    *,
    store: Path,
    clone: Path,
    protocol: Path | None = None,
    out: Path | None = None,
) -> Path:
    """Write the archive of the study in `directory`, logged to `store`, as
    `<study>-archive.tar.gz` beside its ledger unless `out` says otherwise.
    Nothing is written unless the export agrees with the ledger's tally and
    the check finds nothing in the files as they will be published, and the
    report rebuilt from them agrees with their ledger."""
    log = directory / "ledger.jsonl"
    opened = [
        e for e in ledger.read(log, repair=False) if e["event"] == "comparison_started"
    ]
    if len(opened) != 1:
        raise ArchiveError(f"{log} holds {len(opened)} comparisons, not one")
    study, comparison = opened[0]["study"], opened[0]["run_id"]
    reader = messages.Reader(clone)
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch) / study
        export = root / "export"
        tracking.export(store, study, comparison, export)
        for path in export.glob("artifacts/*/attempt_record.json"):
            record = reader.trim(json.loads(path.read_text()), "attempt_record/v1")
            path.write_text(json.dumps(record, indent=2))
            events = path.with_name("tool_events.json")
            if events.exists():
                events.write_text(json.dumps(record.get("tool_events", []), indent=2))
        shutil.copy(log, root / "ledger.jsonl")
        if protocol is not None:
            shutil.copy(protocol, root / "protocol.toml")
        home = str(Path.home()).encode()
        if len(home) > 1:  # a home of / would turn every path into ~
            for path in _files(root):
                path.write_bytes(path.read_bytes().replace(home, b"~"))
        if problems := check(root):
            raise ArchiveError("the archive would publish " + "; ".join(problems))
        staged = root / "protocol.toml"
        analyse(
            export,
            root / "ledger.jsonl",
            staged.read_bytes() if staged.exists() else None,
        )
        out = out or directory / f"{study}-archive.tar.gz"
        with tarfile.open(out, "w:gz") as tar:
            tar.add(root, arcname=study, filter=_anonymous)
    return out


def check(root: Path) -> list[str]:
    """Every credential, reasoning field and home-directory path in the files
    under `root`."""
    home = str(Path.home())
    problems = []
    for path in _files(root):
        name = path.relative_to(root).as_posix()
        text = path.read_bytes().decode("utf-8", "replace")
        if CREDENTIAL.search(text):
            problems.append(f"a credential in {name}")
        if len(home) > 1 and home in text:
            problems.append(f"the home directory in {name}")
        if path.suffix in (".json", ".jsonl"):
            try:
                if REASONING & _keys(path, text):
                    problems.append(f"a reasoning field in {name}")
            except json.JSONDecodeError:
                problems.append(f"unreadable JSON in {name}, which cannot be checked")
    return problems


def rebuild(
    path: Path, out: Path
) -> tuple[report.Report, protocol.Decision | None, Path]:
    """Rebuild the report from the archive at `path`, unpacked into `out`, with
    the archived protocol's rule if there is one, and check it against the
    archived ledger's tally. Returns the report, the verdict and the HTML."""
    if out.exists() and any(out.iterdir()):
        raise ArchiveError(f"{out} is not empty: rebuild into a new directory")
    with tarfile.open(path) as tar:
        tops = {member.name.split("/")[0] for member in tar.getmembers()}
        if len(tops) != 1:
            raise ArchiveError(f"{path} holds {len(tops)} studies, not one")
        tar.extractall(out, filter="data")
    root = out / tops.pop()
    rules = root / "protocol.toml"
    built, decision, _ = protocol.analyse(
        root / "export",
        root / "ledger.jsonl",
        rules.read_bytes() if rules.exists() else None,
    )
    html = root / "export" / "report.html"
    html.write_text(report.render(built, decision), encoding="utf-8")
    return built, decision, html


def _anonymous(member: tarfile.TarInfo) -> tarfile.TarInfo:
    """A member that names no account: tar would record the writer's."""
    member.uid = member.gid = 0
    member.uname = member.gname = ""
    return member


def _files(root: Path) -> Iterator[Path]:
    return (path for path in sorted(root.rglob("*")) if path.is_file())


def _keys(path: Path, text: str) -> set[str]:
    def walk(value: Any) -> Iterator[str]:
        if isinstance(value, dict):
            for key, inner in value.items():
                yield key
                yield from walk(inner)
        elif isinstance(value, list):
            for inner in value:
                yield from walk(inner)

    lines = text.splitlines() if path.suffix == ".jsonl" else [text]
    return {key for line in lines if line.strip() for key in walk(json.loads(line))}
