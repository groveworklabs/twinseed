"""The report: one static HTML file built from Twinseed's export alone, and
checked against an independent tally from the ledger before it is written.

DuckDB reads the export's JSON Lines and builds every scheduled slot, the
pairs, each variant's measures, each task's B-minus-A differences and the
denominator audit. A pair counts only when both its slots have a scored
attempt; an incomplete pair is withheld from every measure and statistic, and
makes the result inconclusive. Tokens are each scored attempt's input plus
output tokens from its own record; a pair in which either count is unavailable
leaves the token measures, and its attempt is listed. Jinja2 renders it all as
tables and inline SVG, with no script and nothing fetched, so the report opens
with the network off.
"""

import math
from dataclasses import dataclass
from fractions import Fraction
from importlib import resources
from pathlib import Path
from typing import TYPE_CHECKING, Any

import duckdb
import jinja2

from twinseed import ledger, stats

if TYPE_CHECKING:
    from twinseed.protocol import Decision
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
    # Every scheduled slot: its attempts, how many were scored, and its pass.
    slots: list[dict[str, Any]]
    # Per variant, over complete pairs only: how many passed, and how many pairs.
    totals: dict[str, tuple[int, int]]
    # Per variant, over complete pairs: attempts, passed, first_passed,
    # tool_calls and elapsed_seconds; and over the pairs with both token
    # counts: token_attempts, tokens and token_passed.
    measures: dict[str, dict[str, Any]]
    export_digest: str
    # B's pass rate less A's, per task, over its complete pairs, and their
    # interval and test; none with fewer than two such tasks.
    pass_differences: dict[str, Fraction]
    pass_interval: stats.Interval | None
    pass_test: stats.SignFlip | None
    # B's tokens per attempt less A's, likewise, over pairs with both counts.
    token_differences: dict[str, Fraction]
    token_interval: stats.Interval | None
    token_test: stats.SignFlip | None
    # Scored attempts in complete pairs whose token count is unavailable.
    unavailable: list[dict[str, Any]]

    @property
    def incomplete(self) -> list[Pair]:
        return [pair for pair in self.pairs if pair.outcome == "incomplete"]

    @property
    def voided(self) -> list[dict[str, Any]]:
        """Every attempt that was not scored."""
        return [attempt for attempt in self.attempts if not attempt["scored"]]

    @property
    def retries(self) -> list[dict[str, Any]]:
        """Every retry of a slot, and every attempt whose patch was graded twice."""
        return [a for a in self.attempts if a["supersedes"] or a["regraded"]]


def build(
    export: Path,
    *,
    resamples: int = stats.RESAMPLES,
    seed: int = stats.SEED,
    level: float = stats.LEVEL,
) -> Report:
    """The report's content, from the export in `export` alone, with the
    bootstrap settings given, which are a protocol's when there is one."""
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
        # A comparison logged before its schedule was recorded has only the
        # slots it ran.
        scheduled = sorted(
            {(a["task"], a["repetition"], a["variant"]) for a in attempts}
            if comparison["tasks"] is None
            else {
                (task, repetition, variant)
                for task in comparison["tasks"]
                for repetition in range(1, comparison["repetitions"] + 1)
                for variant in "ab"
            }
        )
        db.execute(
            "CREATE TABLE schedule (task VARCHAR, repetition INTEGER, variant VARCHAR)"
        )
        if scheduled:
            db.executemany("INSERT INTO schedule VALUES (?, ?, ?)", scheduled)
        db.execute(
            "CREATE TABLE slots AS"
            " SELECT s.task, s.repetition, s.variant,"
            " count(r.twinseed_run_id) AS attempts,"
            " count(*) FILTER (WHERE r.scored) AS scored,"
            " bool_or(r.pass) FILTER (WHERE r.scored) AS pass,"
            " coalesce(bool_or(r.pass) FILTER (WHERE r.scored AND r.attempt = 1),"
            " false) AS first_pass,"
            " any_value(r.input_tokens + r.output_tokens) FILTER (WHERE r.scored)"
            " AS tokens,"
            " any_value(r.tool_calls) FILTER (WHERE r.scored) AS tool_calls,"
            " any_value(r.elapsed_seconds) FILTER (WHERE r.scored)"
            " AS elapsed_seconds"
            " FROM schedule s LEFT JOIN runs r ON r.kind = 'attempt'"
            " AND r.task = s.task AND r.repetition = s.repetition"
            " AND r.variant = s.variant"
            " GROUP BY s.task, s.repetition, s.variant"
        )
        slots = _rows(db, "SELECT * FROM slots ORDER BY task, repetition, variant")
        db.execute(
            "CREATE TABLE pairs AS SELECT task, repetition,"
            " any_value(pass) FILTER (WHERE variant = 'a') AS a,"
            " any_value(pass) FILTER (WHERE variant = 'b') AS b"
            " FROM slots GROUP BY task, repetition"
        )
        pairs = [
            Pair(*row)
            for row in db.execute(
                "SELECT * FROM pairs ORDER BY task, repetition"
            ).fetchall()
        ]
        differences = {
            task: Fraction(int(difference), count)
            for task, difference, count in db.execute(
                "SELECT task, sum(b::INTEGER - a::INTEGER), count(*) FROM pairs"
                " WHERE a IS NOT NULL AND b IS NOT NULL GROUP BY task ORDER BY task"
            ).fetchall()
        }
        # The slots of complete pairs, each marked when both its pair's
        # token counts are available.
        db.execute(
            "CREATE TABLE counted AS"
            " SELECT *, count(tokens) OVER pair = 2 AS token_pair FROM slots"
            " WINDOW pair AS (PARTITION BY task, repetition)"
            " QUALIFY count(pass) OVER pair = 2"
        )
        measures = {
            row.pop("variant"): row
            for row in _rows(
                db,
                "SELECT v.variant, count(c.task) AS attempts,"
                " count(c.task) FILTER (WHERE c.pass) AS passed,"
                " count(c.task) FILTER (WHERE c.first_pass) AS first_passed,"
                " sum(c.tool_calls) AS tool_calls,"
                " sum(c.elapsed_seconds) AS elapsed_seconds,"
                " count(c.task) FILTER (WHERE c.token_pair) AS token_attempts,"
                " sum(c.tokens) FILTER (WHERE c.token_pair) AS tokens,"
                " count(c.task) FILTER (WHERE c.token_pair AND c.pass)"
                " AS token_passed"
                " FROM (VALUES ('a'), ('b')) v(variant)"
                " LEFT JOIN counted c ON c.variant = v.variant"
                " GROUP BY v.variant",
            )
        }
        token_differences = {
            task: Fraction(int(difference), count)
            for task, difference, count in db.execute(
                "SELECT task, sum(CASE variant WHEN 'b' THEN tokens ELSE -tokens END),"
                " count(*) FILTER (WHERE variant = 'b')"
                " FROM counted WHERE token_pair GROUP BY task ORDER BY task"
            ).fetchall()
        }
        unavailable = _rows(
            db,
            "SELECT task, variant, repetition FROM counted WHERE tokens IS NULL"
            " ORDER BY task, repetition, variant",
        )
    counted = {(p.task, p.repetition) for p in pairs if p.outcome != "incomplete"}
    for slot in slots:
        slot["withheld"] = (slot["task"], slot["repetition"]) not in counted
    passes, tokens = list(differences.values()), list(token_differences.values())

    def bootstrap(values: list[Fraction]) -> stats.Interval:
        return stats.bootstrap(values, resamples=resamples, seed=seed, level=level)

    return Report(
        comparison=comparison,
        pairs=pairs,
        attempts=attempts,
        slots=slots,
        totals={v: (m["passed"], m["attempts"]) for v, m in measures.items()},
        measures=measures,
        export_digest=ledger.digest(path.read_bytes()),
        pass_differences=differences,
        pass_interval=bootstrap(passes) if len(passes) >= 2 else None,
        pass_test=stats.sign_flip(passes) if len(passes) >= 2 else None,
        token_differences=token_differences,
        token_interval=bootstrap(tokens) if len(tokens) >= 2 else None,
        token_test=stats.sign_flip(tokens) if len(tokens) >= 2 else None,
        unavailable=unavailable,
    )


# What the check compares for each attempt: its pass, none when not scored,
# and its token counts.
CHECKED = ("pass", "input_tokens", "output_tokens")


def tally(log: Path) -> dict[str, dict[str, Any]]:
    """Every finished attempt, by run ID, from the ledger alone: whether it
    passed, none when it was not scored, and its token counts."""
    found = {}
    for event in ledger.read(log, repair=False):
        if event["event"] != "attempt_finished":
            continue
        attempt = AttemptFinished.model_validate(event)
        found[attempt.run_id] = {
            "pass": attempt.passed if attempt.scored else None,
            "input_tokens": attempt.input_tokens,
            "output_tokens": attempt.output_tokens,
        }
    return found


def reconcile(report: Report, counted: dict[str, dict[str, Any]]) -> None:
    """Fail unless the report and the tally agree on every attempt."""
    reported = {
        row["twinseed_run_id"]: {key: row[key] for key in CHECKED}
        for row in report.attempts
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
            f"{len(problems)} attempts: " + "; ".join(problems)
        )


def render(report: Report, decision: "Decision | None" = None) -> str:
    template = resources.files("twinseed").joinpath("report.html.j2").read_text()
    environment = jinja2.Environment(
        autoescape=True, undefined=jinja2.StrictUndefined, keep_trailing_newline=True
    )
    environment.filters["points"] = _points
    environment.filters["tokens"] = _tokens
    environment.filters["duration"] = _duration
    tasks = sorted(
        {pair.task for pair in report.pairs} | {a["task"] for a in report.attempts}
    )
    by_task: dict[str, dict[str, Any]] = {}
    for task in tasks:
        pairs = [pair for pair in report.pairs if pair.task == task]
        complete = [pair for pair in pairs if pair.outcome != "incomplete"]
        by_task[task] = {
            "pairs": pairs,
            "attempts": [a for a in report.attempts if a["task"] == task],
            "counts": {o: sum(p.outcome == o for p in pairs) for o in OUTCOMES},
            "rates": {
                "a": _rate([pair.a for pair in complete]),
                "b": _rate([pair.b for pair in complete]),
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
        pairs=report.pairs,
        incomplete=report.incomplete,
        slots=report.slots,
        voided=report.voided,
        retries=report.retries,
        decision=decision,
        pass_interval=report.pass_interval,
        pass_test=report.pass_test,
        measures=report.measures,
        token_interval=report.token_interval,
        token_test=report.token_test,
        unavailable=report.unavailable,
        zero_standard_error=stats.ZERO_STANDARD_ERROR,
        checked=len(report.attempts),
        export_digest=report.export_digest,
    )


def _rows(db: duckdb.DuckDBPyConnection, query: str) -> list[dict[str, Any]]:
    cursor = db.execute(query)
    names = [column[0] for column in cursor.description or []]
    return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]


def _tokens(count: float, signed: bool = False) -> str:
    """A token count, whole and grouped in thousands, signed for a difference."""
    if math.isinf(count):
        return "+∞" if count > 0 else "−∞"
    return f"{count:{'+' if signed else ''},.0f}".replace("-", "−")


def _duration(seconds: float) -> str:
    minutes, seconds = divmod(round(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min {seconds} s"


def _points(difference: float) -> str:
    """A difference in rate as signed percentage points."""
    if math.isinf(difference):
        return "+∞" if difference > 0 else "−∞"
    return f"{difference * 100:+.1f}".replace("-", "−")


def _rate(passes: list[bool | None]) -> float | None:
    scored = [passed for passed in passes if passed is not None]
    return sum(scored) / len(scored) if scored else None
