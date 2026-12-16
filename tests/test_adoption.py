"""The adoption rule, applied from a protocol file: the rule case by case, and
each of its branches produced by a scripted study through the whole evaluator.
"""

import json
import math
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from mlflow import MlflowClient

from twinseed import protocol, tracking
from twinseed.__main__ import main
from twinseed.grader import GraderImage
from twinseed.protocol import ProtocolError
from twinseed.report import Pair, Report
from twinseed.stats import Interval, SignFlip

PROTOCOL = Path("studies/scripted/protocol.toml")
MANIFEST = Path("studies/scripted/manifest.toml")
PATCHES = MANIFEST.parent / "patches"
RULES = protocol.load(PROTOCOL.read_bytes())


def interval(low: float, high: float) -> Interval:
    return Interval(
        estimate=(low + high) / 2, standard_error=1.0, low=low, high=high,
        level=0.95, resamples=9999, seed=20261216,
    )  # fmt: skip


def settled(**changes: Any) -> Report:
    """A complete study of two tasks in which B passes as often as A and uses
    fewer tokens, so that every condition of the rule holds."""
    built = Report(
        comparison={"repetitions": 1},
        pairs=[Pair("one", 1, True, True), Pair("two", 1, False, False)],
        attempts=[], slots=[{"attempts": 1}] * 4, totals={}, measures={},
        export_digest="", pass_differences={}, pass_interval=interval(0.0, 0.0),
        pass_test=SignFlip(1.0, 0, 2), token_differences={},
        token_interval=interval(-500.0, -100.0), token_test=SignFlip(0.04, 2, 2),
        unavailable=[],
    )  # fmt: skip
    return replace(built, **changes)


def rules(**changes: Any) -> protocol.Protocol:
    return RULES.model_copy(update=changes)


def test_the_scripted_protocol_states_every_part_of_the_analysis() -> None:
    assert RULES.outcomes == ("pass_rate", "tokens_per_attempt")
    assert (RULES.repetitions, RULES.margin, RULES.horizon) == (1, 0.16, "fixed")
    assert (RULES.bootstrap.resamples, RULES.bootstrap.seed) == (9999, 20261216)
    assert RULES.bootstrap.level == 0.95
    assert RULES.minimum_detectable_effect.pass_rate == 0.19
    assert set(RULES.void) == {
        "infrastructure_failure",
        "rejected_record",
        "grader_failure",
    }
    assert RULES.p_values == "reported"


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        ("margin = 0.16", "margin = 1.5"),
        ('horizon = "fixed"', 'horizon = "until it looks good"'),
        ('p_values = "reported"', 'p_values = "sometimes"'),
        ('outcomes = ["pass_rate", "tokens_per_attempt"]', 'outcomes = ["pass_rate"]'),
        ("repetitions = 1\n", "repetitions = 1\nretries = 3\n"),
    ],
)
def test_a_protocol_that_does_not_state_the_analysis_is_refused(
    change: str, problem: str
) -> None:
    text = PROTOCOL.read_text().replace(change, problem)

    with pytest.raises(ProtocolError, match="the protocol is not valid"):
        protocol.load(text.encode())


def test_b_is_recommended_when_every_condition_holds() -> None:
    decided = protocol.decide(settled(), RULES, "sha256:" + "1" * 64)

    assert decided.verdict == "recommend B"
    assert decided.protocol_digest == "sha256:" + "1" * 64


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"token_interval": interval(100.0, 900.0)}, "more tokens per attempt"),
        ({"pass_interval": interval(-0.5, -0.17)}, "loses more than the margin"),
    ],
)
def test_b_is_not_recommended_when_an_interval_is_against_it(
    changes: dict[str, Any], reason: str
) -> None:
    decided = protocol.decide(settled(**changes), RULES, "sha256:")

    assert decided.verdict == "do not recommend B"
    assert any(reason in r for r in decided.reasons), decided.reasons


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        # Strict endpoints: zero and the margin themselves do not count.
        ({"token_interval": interval(-500.0, 0.0)}, "does not lie wholly below"),
        ({"pass_interval": interval(-0.16, 0.1)}, "reaches a loss of the margin"),
        (
            {"pairs": [Pair("one", 1, True, True), Pair("two", 1, False, None)]},
            "1 of 2 pairs is incomplete",
        ),
        ({"slots": [{"attempts": 1}] * 3 + [{"attempts": 0}]}, "fixed horizon"),
        ({"comparison": {"repetitions": 2}}, "ran 2 repetitions"),
        (
            {"unavailable": [{"task": "one", "variant": "b", "repetition": 1}]},
            "token count",
        ),
        ({"pass_interval": None, "pass_test": None}, "too few complete tasks"),
    ],
)
def test_anything_short_of_the_rule_is_inconclusive_with_its_reason(
    changes: dict[str, Any], reason: str
) -> None:
    decided = protocol.decide(settled(**changes), RULES, "sha256:")

    assert decided.verdict == "inconclusive"
    assert any(reason in r for r in decided.reasons), decided.reasons


def test_a_void_the_protocol_does_not_allow_makes_the_result_inconclusive() -> None:
    ungradable = {
        "task": "two", "variant": "a", "repetition": 1, "attempt": 1,
        "scored": False, "stop_reason": "finished", "rejected": None,
        "verdict": "grader_failure",
    }  # fmt: skip
    strict = rules(void=["infrastructure_failure", "rejected_record"])

    decided = protocol.decide(settled(attempts=[ungradable]), strict, "sha256:")

    assert decided.verdict == "inconclusive"
    assert any("voided for grader_failure" in r for r in decided.reasons)
    assert protocol.decide(
        settled(attempts=[ungradable]), RULES, "sha256:"
    ).verdict == ("recommend B")


def test_p_values_decide_only_when_the_protocol_says_so() -> None:
    weak = settled(token_test=SignFlip(0.0625, 2, 2))

    assert protocol.decide(weak, RULES, "sha256:").verdict == "recommend B"
    decided = protocol.decide(weak, rules(p_values="decide"), "sha256:")
    assert decided.verdict == "inconclusive"
    assert any("p-value" in r for r in decided.reasons)


# Each task's patch, the same for A and B, so that their pass rates match.
SAME = {
    "timezone-boundary": "timezone-boundary-a",
    "duplicate-collection": "duplicate-collection-a",
    "empty-queue": "empty-queue-a",
    "rounding-rule": "rounding-rule-a",
    "return-window-cutoff": "return-window-cutoff-b",
    "missing-receipt-field": "missing-receipt-field-a",
}
TOKENS_A = [20000, 15000, 12000, 18000, 22000, 16000]
FEWER = [16000, 13500, 9000, 15500, 17000, 14500]
MORE = [2 * a - b for a, b in zip(TOKENS_A, FEWER, strict=True)]


def scripted(directory: Path, tokens_b: list[int]) -> Path:
    """A scripted study like the demo, in which A and B pass the same tasks and
    B's input tokens are `tokens_b`. Returns its manifest."""
    directory.mkdir()
    shutil.copy(MANIFEST, directory / "manifest.toml")
    canned = "".join(
        f'[{task}.{variant}]\nstop_reason = "finished"\n'
        f'patch = "{(PATCHES / f"{patch}.patch").resolve()}"\n'
        f"seconds = 120\ntool_calls = 6\ninput_tokens = {tokens}\n"
        "output_tokens = 1000\n\n"
        for (task, patch), a, b in zip(SAME.items(), TOKENS_A, tokens_b, strict=True)
        for variant, tokens in (("a", a), ("b", b))
    )
    (directory / "attempts.toml").write_text(canned)
    return directory / "manifest.toml"


@pytest.mark.parametrize(
    ("tokens_b", "verdict"),
    [(FEWER, "recommend B"), (MORE, "do not recommend B")],
    ids=["fewer tokens", "more tokens"],
)
def test_a_scripted_study_produces_each_decisive_verdict(
    tmp_path: Path,
    image: GraderImage,
    capsys: pytest.CaptureFixture[str],
    tokens_b: list[int],
    verdict: str,
) -> None:
    manifest = scripted(tmp_path / "definition", tokens_b)
    study, store = tmp_path / "study", tmp_path / "mlflow"
    assert main(["run", str(manifest), "--directory", str(study)]) == 0
    assert main(["log", str(study), "--store", str(store)]) == 0
    capsys.readouterr()

    arguments = ["report", str(study), "--store", str(store)]
    assert main([*arguments, "--protocol", str(PROTOCOL)]) == 0

    assert f"Verdict: {verdict}." in capsys.readouterr().out
    html = (study / "export" / "report.html").read_text()
    assert f"<strong>Verdict: {verdict}</strong>" in html
    # The verdict is written back to the comparison's parent run.
    client = MlflowClient(tracking_uri=f"sqlite:///{store / 'mlflow.db'}")
    experiment = client.get_experiment_by_name("scripted")
    assert experiment is not None
    [parent] = client.search_runs(
        [experiment.experiment_id], "tags.`twinseed.kind` = 'comparison'"
    )
    assert parent.data.tags["twinseed.adoption"] == verdict
    assert parent.data.metrics["recommend_b"] == float(verdict == "recommend B")
    assert parent.data.metrics["inconclusive"] == 0.0
    path = client.download_artifacts(parent.info.run_id, "verdict.json", str(tmp_path))
    written = json.loads(Path(path).read_text())
    assert written["verdict"] == verdict
    assert written["protocol"]["margin"] == 0.16
    assert written["tokens_per_attempt"]["nonzero"] == 6
    # A later analysis with no pass-rate interval leaves none of this one's.
    key = parent.data.tags[tracking.RUN_ID]
    tracking.log_verdict(store, "scripted", key, written | {"pass_rate": None})
    [again] = client.search_runs(
        [experiment.experiment_id], "tags.`twinseed.kind` = 'comparison'"
    )
    assert math.isnan(again.data.metrics["pass_rate.low"])
    assert again.data.metrics["tokens_per_attempt.nonzero"] == 6
