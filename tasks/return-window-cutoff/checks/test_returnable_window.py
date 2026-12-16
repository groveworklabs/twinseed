"""The return window closes at midnight on the location's clock, 15 local days on."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pytest
from parcel_desk import ParcelDeskError
from parcel_desk.db import open_database
from parcel_desk.returns import record_return, returnable_orders
from parcel_desk.seed import load_seed

Returnable = Callable[[str, str], list[str | None]]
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


def collected(order_id: str, location_id: str, collected_at: str) -> dict[str, str]:
    return {
        "order_id": order_id,
        "location_id": location_id,
        "status": "ready",
        "placed_at": "2026-01-01T00:00:00Z",
        "ready_at": "2026-01-02T00:00:00Z",
        "collected_at": collected_at,
    }


@pytest.fixture
def shop(tmp_path: Path) -> Callable[[list[dict[str, str]]], Returnable]:
    """Seed these orders; give back the IDs of a location's returnable orders."""

    def seed(orders: list[dict[str, str]]) -> Returnable:
        path = tmp_path / "shop.sqlite3"
        with open_database(path) as connection:
            load_seed(connection, {"locations": LOCATIONS, "orders": orders})

        def returnable(location_id: str, at: str) -> list[str | None]:
            with open_database(path) as connection:
                found = returnable_orders(
                    connection, location_id, datetime.fromisoformat(at)
                )
            return [order["order_id"] for order in found]

        return returnable

    return seed


def test_a_morning_collections_window_runs_to_local_midnight(
    shop: Callable[[list[dict[str, str]]], Returnable],
) -> None:
    # Collected at 10:00 on 27 March in Toronto, the same day in UTC. The
    # window closes at midnight starting 11 April there: 04:00 UTC.
    returnable = shop([collected("ord-1", "loc-orchard", "2026-03-27T14:00:00Z")])

    assert returnable("loc-orchard", "2026-04-11T03:59:59Z") == ["ord-1"]
    assert returnable("loc-orchard", "2026-04-11T04:00:00Z") == []


def test_the_window_closes_on_the_clock_in_force_at_its_end(
    shop: Callable[[list[dict[str, str]]], Returnable],
) -> None:
    # Collected at noon on 28 March in London, still on GMT. The window closes
    # at midnight starting 12 April, by then BST: 23:00 UTC on 11 April.
    returnable = shop([collected("ord-1", "loc-harbour", "2026-03-28T12:00:00Z")])

    assert returnable("loc-harbour", "2026-04-11T22:59:59Z") == ["ord-1"]
    assert returnable("loc-harbour", "2026-04-11T23:00:00Z") == []


def test_a_collection_after_local_midnight_counts_from_its_local_day(
    shop: Callable[[list[dict[str, str]]], Returnable],
) -> None:
    # Collected at 00:30 on 11 June in London, still 10 June in UTC. The
    # window closes at midnight starting 26 June there: 23:00 UTC on 25 June.
    returnable = shop([collected("ord-1", "loc-harbour", "2026-06-10T23:30:00Z")])

    assert returnable("loc-harbour", "2026-06-25T12:00:00Z") == ["ord-1"]
    assert returnable("loc-harbour", "2026-06-25T22:59:59Z") == ["ord-1"]
    assert returnable("loc-harbour", "2026-06-25T23:00:00Z") == []


def test_only_that_locations_collected_unreturned_orders_are_listed(
    tmp_path: Path,
) -> None:
    orders = [
        collected("ord-4", "loc-harbour", "2026-03-29T09:00:00Z"),
        collected("ord-2", "loc-harbour", "2026-03-28T09:00:00Z"),
        collected("ord-3", "loc-harbour", "2026-03-28T10:00:00Z"),
        collected("ord-5", "loc-orchard", "2026-03-28T14:00:00Z"),
        {
            "order_id": "ord-1",
            "location_id": "loc-harbour",
            "status": "ready",
            "placed_at": "2026-01-01T00:00:00Z",
            "ready_at": "2026-01-02T00:00:00Z",
        },
    ]
    at = datetime.fromisoformat("2026-04-01T12:00:00Z")
    with open_database(tmp_path / "shop.sqlite3") as connection:
        load_seed(connection, {"locations": LOCATIONS, "orders": orders})
        record_return(connection, "ord-3", "Damaged", at=at)
        found = returnable_orders(connection, "loc-harbour", at)

    # Oldest placed first, then by order ID, as list_orders gives them.
    assert [order["order_id"] for order in found] == ["ord-2", "ord-4"]


def test_an_unknown_location_is_refused(tmp_path: Path) -> None:
    with open_database(tmp_path / "shop.sqlite3") as connection:
        load_seed(connection, {"locations": LOCATIONS, "orders": []})
        with pytest.raises(ParcelDeskError, match="no location"):
            returnable_orders(
                connection, "loc-nowhere", datetime.fromisoformat("2026-04-01T12:00Z")
            )
