"""A day is the location's calendar day, from midnight to midnight on its clock."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from parcel_desk import ParcelDeskError
from parcel_desk.db import open_database
from parcel_desk.orders import orders_ready_on
from parcel_desk.seed import load_seed

ReadyOn = Callable[[str, date], list[str]]
LOCATIONS = [
    {
        "location_id": "loc-orchard",
        "name": "Orchard Lane",
        "time_zone": "America/Toronto",
    },
    {
        "location_id": "loc-harbour",
        "name": "Harbour Street",
        "time_zone": "Europe/London",
    },
]


def ready(order_id: str, location_id: str, ready_at: str) -> dict[str, str]:
    return {
        "order_id": order_id,
        "location_id": location_id,
        "status": "ready",
        "placed_at": "2026-01-01T00:00:00Z",
        "ready_at": ready_at,
    }


@pytest.fixture
def shop(tmp_path: Path) -> Callable[[list[dict[str, str]]], ReadyOn]:
    """Seed these orders; give back the IDs of the orders ready on a day."""

    def seed(orders: list[dict[str, str]]) -> ReadyOn:
        path = tmp_path / "shop.sqlite3"
        with open_database(path) as connection:
            load_seed(connection, {"locations": LOCATIONS, "orders": orders})

        def ready_on(location_id: str, day: date) -> list[str]:
            with open_database(path) as connection:
                found = orders_ready_on(connection, location_id, day)
            return [order["order_id"] for order in found]

        return ready_on

    return seed


def test_the_local_day_ends_at_local_midnight(
    shop: Callable[[list[dict[str, str]]], ReadyOn],
) -> None:
    ready_on = shop(
        [
            # 23:59:59 on 27 March in Toronto, and its next second.
            ready("eve", "loc-orchard", "2026-03-28T03:59:59Z"),
            ready("dawn", "loc-orchard", "2026-03-28T04:00:00Z"),
        ]
    )

    assert ready_on("loc-orchard", date(2026, 3, 27)) == ["eve"]
    assert ready_on("loc-orchard", date(2026, 3, 28)) == ["dawn"]


def test_a_day_east_of_utc_starts_before_utc_midnight(
    shop: Callable[[list[dict[str, str]]], ReadyOn],
) -> None:
    ready_on = shop(
        [
            # 23:59:59 on 10 June in London's summer time, and 00:30 on 11 June.
            ready("late", "loc-harbour", "2026-06-10T22:59:59Z"),
            ready("early", "loc-harbour", "2026-06-10T23:30:00Z"),
        ]
    )

    assert ready_on("loc-harbour", date(2026, 6, 10)) == ["late"]
    assert ready_on("loc-harbour", date(2026, 6, 11)) == ["early"]


def test_the_day_the_clocks_change_keeps_its_own_midnights(
    shop: Callable[[list[dict[str, str]]], ReadyOn],
) -> None:
    # London's clocks go forward at 01:00 UTC on 29 March 2026: that day runs
    # from 00:00 UTC to 23:00 UTC.
    ready_on = shop(
        [
            ready("before", "loc-harbour", "2026-03-28T23:59:59Z"),
            ready("first", "loc-harbour", "2026-03-29T00:00:00Z"),
            ready("last", "loc-harbour", "2026-03-29T22:59:59Z"),
            ready("next", "loc-harbour", "2026-03-29T23:00:00Z"),
        ]
    )

    assert ready_on("loc-harbour", date(2026, 3, 28)) == ["before"]
    assert ready_on("loc-harbour", date(2026, 3, 29)) == ["first", "last"]
    assert ready_on("loc-harbour", date(2026, 3, 30)) == ["next"]


def test_only_that_locations_ready_orders_are_listed(
    shop: Callable[[list[dict[str, str]]], ReadyOn],
) -> None:
    ready_on = shop(
        [
            ready("toronto", "loc-orchard", "2026-03-27T16:00:00Z"),
            ready("london", "loc-harbour", "2026-03-27T16:00:00Z"),
            {
                "order_id": "waiting",
                "location_id": "loc-orchard",
                "status": "placed",
                "placed_at": "2026-03-27T16:00:00Z",
            },
        ]
    )

    assert ready_on("loc-orchard", date(2026, 3, 27)) == ["toronto"]


def test_an_unknown_location_is_refused(
    shop: Callable[[list[dict[str, str]]], ReadyOn],
) -> None:
    ready_on = shop([])

    with pytest.raises(ParcelDeskError):
        ready_on("loc-nowhere", date(2026, 3, 27))
