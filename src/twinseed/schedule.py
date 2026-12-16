"""The paired schedule: each task and repetition is a pair of an A slot and a B
slot, run one straight after the other, in a balanced order."""

from collections.abc import Sequence

from twinseed.runner import Slot


def pairs(tasks: Sequence[str], repetitions: int) -> list[tuple[Slot, Slot]]:
    """Every pair, repetition by repetition, each with its slots in run order.

    Which variant runs first alternates from one repetition to the next
    within a task, and from one task to the next. So within each task A runs
    first in half the pairs, or in one more or one fewer when the
    repetitions are odd, and across tasks the same holds.
    """
    schedule = []
    for repetition in range(1, repetitions + 1):
        for index, task in enumerate(tasks):
            a = Slot(task=task, variant="a", repetition=repetition)
            b = Slot(task=task, variant="b", repetition=repetition)
            schedule.append((a, b) if (index + repetition) % 2 else (b, a))
    return schedule
