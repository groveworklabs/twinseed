"""The protocol: the outcomes, the analysis and the adoption rule a
comparison's verdict follows, in a TOML file fixed before the attempts are
scored. A held-out study's protocol is frozen and pushed before its first
attempt; `twinseed report --protocol` applies one to a study's report.

The rule is the brief's release gate. B is recommended only if every pair is
gradable, B's tokens per attempt are lower with an interval wholly below zero,
and B's pass-rate interval lies wholly above a loss of the margin, endpoints
strict. An interval wholly against B, on either outcome, does not recommend
it. Anything else is inconclusive, and every verdict gives its reasons.
"""

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from twinseed import ledger, report, stats
from twinseed.report import Report
from twinseed.stats import Interval, SignFlip

Verdict = Literal["recommend B", "do not recommend B", "inconclusive"]
Void = Literal["infrastructure_failure", "rejected_record", "grader_failure"]


class ProtocolError(Exception):
    """The protocol file does not state the analysis."""


class Bootstrap(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    resamples: int = Field(ge=39)
    seed: int
    level: float = Field(gt=0, lt=1)
    # The one rule Twinseed has: see stats.ZERO_STANDARD_ERROR.
    zero_standard_error: Literal["zero at the estimate, otherwise infinite"]


class Effects(BaseModel):
    """The smallest differences the design can detect: pass rate as a
    fraction, tokens per attempt in tokens."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    pass_rate: float = Field(gt=0, le=1)
    tokens_per_attempt: float = Field(gt=0)


class Protocol(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    outcomes: tuple[Literal["pass_rate"], Literal["tokens_per_attempt"]]
    repetitions: int = Field(ge=1)
    # The largest pass-rate loss B may show and still be recommended.
    margin: float = Field(gt=0, lt=1)
    bootstrap: Bootstrap
    minimum_detectable_effect: Effects
    # What may void an attempt.
    void: list[Void]
    # The analysis runs once, after every scheduled slot.
    horizon: Literal["fixed"]
    # Whether the tokens sign-flip p-value must also be at most 1 - level.
    p_values: Literal["reported", "decide"]


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    reasons: list[str]
    protocol_digest: str


def load(text: bytes) -> Protocol:
    try:
        return Protocol.model_validate(tomllib.loads(text.decode("utf-8")))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValidationError) as error:
        raise ProtocolError(f"the protocol is not valid: {error}") from error


def analyse(
    export: Path, log: Path, text: bytes | None
) -> tuple[Report, Decision | None, Protocol | None]:
    """Build the report from the export, with the bootstrap settings of the
    protocol in `text` when there is one; check it against the ledger's own
    tally; and give the protocol's verdict."""
    rules = None if text is None else load(text)
    settings = (
        rules.bootstrap.model_dump(exclude={"zero_standard_error"}) if rules else {}
    )
    built = report.build(export, **settings)
    # Nothing goes further unless the report agrees with the ledger's tally.
    report.reconcile(built, report.tally(log))
    if rules is None or text is None:
        return built, None, None
    return built, decide(built, rules, ledger.digest(text)), rules


def decide(report: Report, rules: Protocol, digest: str) -> Decision:
    """The verdict the protocol's rule gives the report, with its reasons."""
    unsettled = []
    if (ran := report.comparison["repetitions"]) != rules.repetitions:
        unsettled.append(
            f"the study ran {ran} repetitions, but the protocol fixes"
            f" {rules.repetitions}"
        )
    if unrun := sum(slot["attempts"] == 0 for slot in report.slots):
        unsettled.append(
            f"{unrun} scheduled {'slot' if unrun == 1 else 'slots'} never ran:"
            " the study is short of its fixed horizon"
        )
    if incomplete := report.incomplete:
        unsettled.append(
            f"{len(incomplete)} of {len(report.pairs)} pairs"
            f" {'is' if len(incomplete) == 1 else 'are'} incomplete: "
            + ", ".join(f"{p.task} repetition {p.repetition}" for p in incomplete)
        )
    for cause in sorted({_cause(a) for a in report.voided} - set(rules.void)):
        unsettled.append(
            f"an attempt was voided for {cause}, which the protocol does not allow"
        )
    if unavailable := report.unavailable:
        named = ", ".join(
            f"{a['task']} {a['variant'].upper()} repetition {a['repetition']}"
            for a in unavailable
        )
        unsettled.append(f"token counts are unavailable for {named}")
    passes, tokens, test = (
        report.pass_interval,
        report.token_interval,
        report.token_test,
    )
    if passes is None or tokens is None or test is None:
        unsettled.append("too few complete tasks for the intervals")
    if unsettled or passes is None or tokens is None or test is None:
        return Decision("inconclusive", unsettled, digest)

    loss = -rules.margin
    against = []
    if tokens.above(0):
        against.append(
            f"B uses more tokens per attempt: its interval, {_tokens(tokens)},"
            " lies wholly above zero"
        )
    if passes.below(loss):
        against.append(
            f"B loses more than the margin in pass rate: its interval,"
            f" {_points(passes)}, lies wholly below {loss * 100:+.1f} points"
        )
    if against:
        return Decision("do not recommend B", against, digest)

    short = []
    if not tokens.below(0):
        short.append(
            f"the tokens-per-attempt interval, {_tokens(tokens)}, does not lie"
            " wholly below zero"
        )
    if not passes.above(loss):
        short.append(
            f"the pass-rate interval, {_points(passes)}, reaches a loss of the"
            f" margin, {loss * 100:+.1f} points"
        )
    alpha = 1 - rules.bootstrap.level
    if rules.p_values == "decide" and test.p_value > alpha:
        short.append(
            f"the tokens sign-flip p-value, {test.p_value:.3f}, is above {alpha:.3f}"
        )
    if short:
        return Decision("inconclusive", short, digest)
    return Decision(
        "recommend B",
        [
            f"every pair is gradable; B uses fewer tokens per attempt,"
            f" {_tokens(tokens)}; and its pass rate, {_points(passes)}, loses less"
            f" than the margin, {loss * 100:+.1f} points"
        ],
        digest,
    )


def summary(decision: Decision, report: Report, rules: Protocol) -> dict[str, Any]:
    """The verdict as the comparison's parent run keeps it, in verdict.json.
    An unbounded endpoint is null."""

    def outcome(
        interval: Interval | None, test: SignFlip | None
    ) -> dict[str, Any] | None:
        if interval is None or test is None:
            return None
        return {
            "estimate": interval.estimate,
            "low": interval.low if math.isfinite(interval.low) else None,
            "high": interval.high if math.isfinite(interval.high) else None,
            "level": interval.level,
            "p_value": test.p_value,
            "nonzero": test.nonzero,
            "tasks": test.tasks,
        }

    return {
        "verdict": decision.verdict,
        "reasons": decision.reasons,
        "protocol_digest": decision.protocol_digest,
        "protocol": rules.model_dump(mode="json"),
        "zero_standard_error": stats.ZERO_STANDARD_ERROR,
        "pass_rate": outcome(report.pass_interval, report.pass_test),
        "tokens_per_attempt": outcome(report.token_interval, report.token_test),
    }


def _cause(attempt: dict[str, Any]) -> Void:
    if attempt["stop_reason"] == "infrastructure_failure":
        return "infrastructure_failure"
    return "rejected_record" if attempt["rejected"] else "grader_failure"


def _tokens(interval: Interval) -> str:
    return f"from {interval.low:+,.0f} to {interval.high:+,.0f} tokens"


def _points(interval: Interval) -> str:
    return f"from {interval.low * 100:+.1f} to {interval.high * 100:+.1f} points"
