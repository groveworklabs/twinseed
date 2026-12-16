from collections import Counter

import pytest

from twinseed.schedule import pairs

TASKS = ["one", "two", "three", "four", "five", "six"]


@pytest.mark.parametrize("repetitions", [1, 2, 4, 10])
def test_every_slot_is_scheduled_once_beside_its_pair(repetitions: int) -> None:
    schedule = pairs(TASKS, repetitions)

    slots = [slot for pair in schedule for slot in pair]
    assert len(slots) == len(set(slots)) == 2 * len(TASKS) * repetitions
    for first, second in schedule:
        assert (first.task, first.repetition) == (second.task, second.repetition)
        assert {first.variant, second.variant} == {"a", "b"}


@pytest.mark.parametrize("repetitions", [2, 4, 10])
def test_within_each_task_a_runs_first_in_half_the_pairs(repetitions: int) -> None:
    a_first = Counter(
        first.task for first, _ in pairs(TASKS, repetitions) if first.variant == "a"
    )

    assert a_first == {task: repetitions // 2 for task in TASKS}


def test_with_one_pair_a_task_a_runs_first_in_half_the_tasks() -> None:
    order = [first.variant for first, _ in pairs(TASKS, 1)]

    assert order == ["a", "b", "a", "b", "a", "b"]


def test_with_odd_repetitions_the_orders_differ_by_one_at_most() -> None:
    a_first = Counter(
        first.task for first, _ in pairs(TASKS, 3) if first.variant == "a"
    )

    assert all(a_first[task] in (1, 2) for task in TASKS)
    assert sum(a_first.values()) == 9
