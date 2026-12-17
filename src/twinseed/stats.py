"""The statistics: a studentized task-level bootstrap interval and Fisher's
exact sign-flip test, over the per-task mean B-minus-A differences.

Each task gives one number: the mean, over its complete pairs, of B's outcome
minus A's. The task is the unit. The bootstrap resamples tasks, each carrying
all its repetitions in its mean, and the test flips each task's sign. The
numbers are exact fractions, so a tie or a zero standard error is exact too.
Standard library only (ADR-0001).
"""

import itertools
import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction

# Until a comparison's protocol fixes them, every report uses these.
RESAMPLES = 9999
SEED = 20261216
LEVEL = 0.95
# The stated rule for a resample whose tasks all have the same mean, so that
# its standard error is zero and its t has no denominator.
ZERO_STANDARD_ERROR = (
    "its t is 0 when its mean equals the estimate,"
    " and otherwise infinite, with the sign of the difference"
)


@dataclass(frozen=True)
class Interval:
    """A two-sided bootstrap-t interval around the mean task difference."""

    estimate: float
    standard_error: float
    low: float
    high: float
    level: float
    resamples: int
    seed: int

    def above(self, value: float) -> bool:
        """Whether the interval lies wholly above `value`: an endpoint exactly
        at it does not count."""
        return self.low > value

    def below(self, value: float) -> bool:
        """Whether the interval lies wholly below `value`, strictly."""
        return self.high < value


@dataclass(frozen=True)
class SignFlip:
    """A two-sided exact sign-flip test of the sum of the task differences."""

    p_value: float
    # How many task differences are not zero: below six, p cannot reach 0.05.
    nonzero: int
    tasks: int


def bootstrap(
    differences: Sequence[Fraction],
    *,
    resamples: int = RESAMPLES,
    seed: int = SEED,
    level: float = LEVEL,
) -> Interval:
    """The studentized bootstrap interval of the mean task difference.

    Each resample draws as many tasks as there are, with replacement, each
    index as `int(random() * n)` from a generator seeded with `seed`: Python
    keeps `random()`'s sequence the same across versions. Its t is its mean's
    distance from the estimate over its own standard error, with the zero
    rule above. With the resamples' t in order, the interval runs from the
    estimate less the k-th largest t times the standard error to the estimate
    less the k-th smallest, where k = rank(resamples, level).
    """
    count = len(differences)
    if count < 2:
        raise ValueError("the bootstrap needs at least two tasks")
    k = rank(resamples, level)
    if k < 1:
        raise ValueError(f"{resamples} resamples are too few for a {level} interval")
    estimate = _mean(differences)
    error = _standard_error(differences)
    draw = random.Random(seed).random
    ordered = sorted(
        _t([differences[int(draw() * count)] for _ in range(count)], estimate)
        for _ in range(resamples)
    )
    centre = float(estimate)
    return Interval(
        estimate=centre,
        standard_error=error,
        low=centre - ordered[resamples - k] * error,
        high=centre - ordered[k - 1] * error,
        level=level,
        resamples=resamples,
        seed=seed,
    )


def rank(resamples: int, level: float) -> int:
    """The k of the interval's order statistics, floor((resamples + 1) *
    (1 - level) / 2), in exact fractions of the level as written: floating
    point puts 0.9 and 0.8 just below a whole number, one rank too few."""
    return math.floor(Fraction(resamples + 1) * (1 - Fraction(str(level))) / 2)


def sign_flip(differences: Sequence[Fraction]) -> SignFlip:
    """Fisher's exact sign-flip test: the share of all 2**n ways of flipping
    the tasks' signs whose sum is at least as far from zero as the observed."""
    observed = abs(Fraction(sum(differences)))
    # shortcut: every sign vector is enumerated, fine to about 20 tasks; past
    # that, enumerate only the non-zero tasks or the sums' distribution.
    extreme = sum(
        abs(Fraction(sum(s * d for s, d in zip(signs, differences, strict=True))))
        >= observed
        for signs in itertools.product((1, -1), repeat=len(differences))
    )
    return SignFlip(
        p_value=extreme / 2 ** len(differences),
        nonzero=sum(d != 0 for d in differences),
        tasks=len(differences),
    )


def _t(resample: list[Fraction], estimate: Fraction) -> float:
    gap = _mean(resample) - estimate
    error = _standard_error(resample)
    if error == 0:
        return 0.0 if gap == 0 else math.copysign(math.inf, gap)
    return float(gap) / error


def _mean(values: Sequence[Fraction]) -> Fraction:
    return Fraction(sum(values)) / len(values)


def _standard_error(values: Sequence[Fraction]) -> float:
    """The standard error of the mean, from the sample standard deviation."""
    mean = _mean(values)
    variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    return math.sqrt(variance / len(values))
