"""The statistics: checked by hand on small examples, against brute force on
random ones, and pinned on a fixed example so that every Python gives the same
interval."""

import math
import random
from fractions import Fraction as F
from typing import Any

import pytest

from twinseed import stats
from twinseed.stats import Interval

SMALL = [F(1), F(1, 2), F(0), F(-1, 4)]
# Twelve tasks at ten repetitions each, the held-out study's shape.
TWELVE = [F(n, 10) for n in (3, 1, 0, 2, -1, 4, 0, 1, 2, -2, 1, 3)]
# Its interval and p-value, as Python 3.12 and 3.15 both give them.
PINNED = (-0.0026034138760916425, 0.22111997598312869)
PINNED_P = 0.0625


def test_the_small_example_gives_the_hand_computed_results() -> None:
    interval = stats.bootstrap(SMALL, resamples=999, seed=1)
    test = stats.sign_flip(SMALL)

    # (1 + 1/2 + 0 - 1/4) / 4 = 5/16.
    assert interval.estimate == 5 / 16
    # The deviations from 5/16 are 11/16, 3/16, -5/16 and -9/16; their squares
    # sum to 236/256, so the variance is 236/768 and the standard error of the
    # mean sqrt(236/768 / 4) = sqrt(59/768).
    assert interval.standard_error == math.sqrt(59 / 768)
    # Flipping the three non-zero tasks gives the sums ±5/4, ±7/4, ±1/4 and
    # ±3/4. Four of the eight are at least 5/4 from zero, and the zero task
    # doubles both counts: 8 of 16.
    assert (test.p_value, test.nonzero, test.tasks) == (0.5, 3, 4)


def test_a_resample_with_zero_standard_error_follows_the_stated_rule() -> None:
    # Every task the same: every resample's mean is the estimate, so each t is
    # 0, and the interval is the estimate itself.
    same = stats.bootstrap([F(1, 2)] * 5, resamples=999, seed=1)
    assert (same.low, same.high) == (0.5, 0.5)

    # Two tasks that differ: a resample that repeats one task has a zero
    # standard error and a mean off the estimate, so its t is infinite. About
    # half the resamples do, so both ends of the interval are unbounded.
    split = stats.bootstrap([F(0), F(1)], resamples=999, seed=1)
    assert (split.low, split.high) == (-math.inf, math.inf)


def test_an_endpoint_exactly_at_zero_or_at_the_margin_does_not_count() -> None:
    def interval(low: float, high: float) -> Interval:
        return Interval(
            estimate=(low + high) / 2, standard_error=0.1, low=low, high=high,
            level=0.95, resamples=999, seed=1,
        )  # fmt: skip

    assert not interval(0.0, 0.3).above(0)
    assert interval(0.01, 0.3).above(0)
    assert not interval(-0.3, 0.0).below(0)
    assert interval(-0.3, -0.01).below(0)
    # A loss no larger than a margin of 0.1: an endpoint at -0.1 is not enough.
    assert not interval(-0.1, 0.2).above(-0.1)
    assert interval(-0.09, 0.2).above(-0.1)


def test_resample_indices_come_only_from_random_random(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[None] = []
    draw = random.Random.random

    def counted(self: random.Random) -> float:
        calls.append(None)
        return draw(self)

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("indices are drawn only through random.random()")

    monkeypatch.setattr(random.Random, "random", counted)
    for name in ("randrange", "randint", "choice", "choices", "sample", "shuffle"):
        monkeypatch.setattr(random.Random, name, forbidden)

    stats.bootstrap(TWELVE, resamples=99, seed=7)

    assert len(calls) == 99 * 12


def test_the_fixed_example_gives_the_same_interval_on_every_python() -> None:
    interval = stats.bootstrap(TWELVE, resamples=9999, seed=20261216)
    test = stats.sign_flip(TWELVE)

    assert interval.estimate == 7 / 60
    assert (interval.low, interval.high) == PINNED
    # All 4,096 sign vectors are counted, so p is a whole number of them.
    assert (test.p_value * 4096).is_integer()
    assert (test.p_value, test.nonzero, test.tasks) == (PINNED_P, 10, 12)


def test_the_sign_flip_test_agrees_with_brute_force_on_random_inputs() -> None:
    draw = random.Random(4)
    for _ in range(60):
        differences = [
            F(draw.randint(-6, 6), draw.randint(1, 5))
            for _ in range(draw.randint(1, 10))
        ]
        observed = abs(F(sum(differences)))
        extreme = 0
        for mask in range(2 ** len(differences)):
            flipped = F(
                sum(-d if mask >> i & 1 else d for i, d in enumerate(differences))
            )
            extreme += abs(flipped) >= observed

        assert stats.sign_flip(differences).p_value == extreme / 2 ** len(differences)


def test_too_few_tasks_or_resamples_are_refused() -> None:
    with pytest.raises(ValueError, match="at least two tasks"):
        stats.bootstrap([F(1)], resamples=999, seed=1)
    with pytest.raises(ValueError, match="too few"):
        stats.bootstrap(SMALL, resamples=19, seed=1)


@pytest.mark.parametrize(
    ("resamples", "level", "rank"),
    [(9999, 0.95, 250), (9999, 0.9, 500), (9999, 0.8, 1000), (999, 0.9, 50),
     (1999, 0.8, 200)],
)  # fmt: skip
def test_the_order_statistic_is_exact_at_every_level(
    resamples: int, level: float, rank: int
) -> None:
    # (resamples + 1) * (1 - level) / 2, which floating point puts just below
    # a whole number at 0.9 and 0.8.
    assert stats.rank(resamples, level) == rank
