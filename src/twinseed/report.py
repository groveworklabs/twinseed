"""The report: one static HTML file built from Twinseed's export alone, and
checked against an independent tally from the ledger before it is written.

DuckDB reads the export's JSON Lines and builds the pairs. Jinja2 renders
them as tables and inline SVG, with no script and nothing fetched, so the
report opens with the network off.
"""

import hashlib
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

import duckdb
import jinja2

from twinseed import ledger
from twinseed.runner import AttemptFinished

OUTCOMES = ("both", "only A", "only B", "neither")


class ReportError(Exception):
    """The report disagrees with the ledger, so it is not written."""


@dataclass(frozen=True)
class Pair:
    task: str
    repetition: int
    a: bool | None
    b: bool | None

    @property
    def outcome(self) -> str:
        """Both pass, only A, only B or neither; incomplete without both sides."""
        if self.a is None or self.b is None:
            return "incomplete"
        return {
            (True, True): "both",
            (True, False): "only A",
            (False, True): "only B",
            (False, False): "neither",
        }[self.a, self.b]


@dataclass(frozen=True)
class Report:
    comparison: dict[str, Any]
    pairs: list[Pair]
    # Every attempt, scored or not, in task, repetition, variant and attempt order.
    attempts: list[dict[str, Any]]
    # Per variant: how many scored attempts passed, and how many were scored.
    totals: dict[str, tuple[int, int]]
    export_digest: str


def build(export: Path) -> Report:
    """The report's content, from the export in `export` alone."""
    path = export / "export.jsonl"
    with duckdb.connect() as db:
        db.execute(
            "CREATE TABLE runs AS"
            " SELECT * FROM read_json(?, format = 'newline_delimited')",
            [str(path)],
        )
        [comparison] = _rows(db, "SELECT * FROM runs WHERE kind = 'comparison'")
        attempts = _rows(
            db,
            "SELECT * FROM runs WHERE kind = 'attempt'"
            " ORDER BY task, repetition, variant, attempt",
        )
        pairs = [
            Pair(*row)
            for row in db.execute(
                "SELECT task, repetition,"
                " bool_or(pass) FILTER (WHERE variant = 'a'),"
                " bool_or(pass) FILTER (WHERE variant = 'b')"
                " FROM runs WHERE kind = 'attempt' AND scored"
                " GROUP BY task, repetition ORDER BY task, repetition"
            ).fetchall()
        ]
        totals = {
            variant: (passed, scored)
            for variant, passed, scored in db.execute(
                "SELECT variant, count(*) FILTER (WHERE pass), count(*)"
                " FROM runs WHERE kind = 'attempt' AND scored GROUP BY variant"
            ).fetchall()
        }
    digest = f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"
    return Report(comparison, pairs, attempts, totals, digest)


def tally(log: Path) -> dict[str, bool]:
    """Whether each scored attempt passed, by run ID, from the ledger alone."""
    passed = {}
    for event in ledger.read(log, repair=False):
        if event["event"] != "attempt_finished":
            continue
        attempt = AttemptFinished.model_validate(event)
        if attempt.scored:
            verdict = attempt.verdict
            passed[attempt.run_id] = verdict is not None and verdict.outcome == "pass"
    return passed


def reconcile(report: Report, counted: dict[str, bool]) -> None:
    """Fail unless the report and the tally agree on every scored attempt."""
    reported = {
        row["twinseed_run_id"]: row["pass"] for row in report.attempts if row["scored"]
    }
    problems = [
        f"{run_id}: the report has {reported.get(run_id, 'nothing')},"
        f" the ledger {counted.get(run_id, 'nothing')}"
        for run_id in sorted(reported.keys() | counted.keys())
        if reported.get(run_id) != counted.get(run_id)
    ]
    if problems:
        raise ReportError(
            "the report disagrees with the ledger on "
            f"{len(problems)} scored attempts: " + "; ".join(problems)
        )


def render(report: Report) -> str:
    template = resources.files("twinseed").joinpath("report.html.j2").read_text()
    environment = jinja2.Environment(
        autoescape=True, undefined=jinja2.StrictUndefined, keep_trailing_newline=True
    )
    tasks = sorted(
        {pair.task for pair in report.pairs} | {a["task"] for a in report.attempts}
    )
    by_task: dict[str, dict[str, Any]] = {}
    for task in tasks:
        pairs = [pair for pair in report.pairs if pair.task == task]
        by_task[task] = {
            "pairs": pairs,
            "attempts": [a for a in report.attempts if a["task"] == task],
            "counts": {o: sum(p.outcome == o for p in pairs) for o in OUTCOMES},
            "rates": {
                "a": _rate([pair.a for pair in pairs]),
                "b": _rate([pair.b for pair in pairs]),
            },
        }
    groups = {
        outcome: sorted({p.task for p in report.pairs if p.outcome == outcome})
        for outcome in (*OUTCOMES, "incomplete")
    }
    return environment.from_string(template).render(
        comparison=report.comparison,
        difference={v: report.comparison[f"difference_{v}"] for v in "ab"},
        totals=report.totals,
        by_task=by_task,
        groups=groups,
        outcomes=OUTCOMES,
        checked=sum(a["scored"] for a in report.attempts),
        export_digest=report.export_digest,
    )


def _rows(db: duckdb.DuckDBPyConnection, query: str) -> list[dict[str, Any]]:
    cursor = db.execute(query)
    names = [column[0] for column in cursor.description or []]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _rate(passes: list[bool | None]) -> float | None:
    scored = [passed for passed in passes if passed is not None]
    return sum(scored) / len(scored) if scored else None
