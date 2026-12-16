"""The longest-waiting ready order is next; with none waiting, nothing is."""

from pathlib import Path
from typing import Any

import pytest
from parcel_desk import ParcelDeskError
from parcel_desk.db import open_database
from parcel_desk.orders import next_to_collect
from parcel_desk.seed import load_seed

LOCATIONS = [
    {
        "location_id": "loc-harbour",
        "name": "Harbour Street",
        "time_zone": "Europe/London",
    },
    {"location_id": "loc-quiet", "name": "Quiet Corner", "time_zone": "Europe/London"},
]


def next_order(tmp_path: Path, orders: list[dict[str, str]], location_id: str) -> Any:
    with open_database(tmp_path / "shop.sqlite3") as connection:
        load_seed(connection, {"locations": LOCATIONS, "orders": orders})
        found = next_to_collect(connection, location_id)
    return None if found is None else found["order_id"]


def order(order_id: str, ready_at: str | None, collected_at: str | None = None) -> Any:
    found: dict[str, str] = {
        "order_id": order_id,
        "location_id": "loc-harbour",
        "status": "placed" if ready_at is None else "ready",
        "placed_at": "2026-03-27T08:00:00Z",
    }
    if ready_at is not None:
        found["ready_at"] = ready_at
    if collected_at is not None:
        found["collected_at"] = collected_at
    return found


def test_a_location_with_no_orders_has_no_next(tmp_path: Path) -> None:
    assert (
        next_order(tmp_path, [order("ord-1", "2026-03-27T09:00:00Z")], "loc-quiet")
        is None
    )


def test_orders_not_yet_ready_are_not_waiting(tmp_path: Path) -> None:
    orders = [order("ord-1", None), order("ord-2", None)]

    assert next_order(tmp_path, orders, "loc-harbour") is None


def test_the_order_ready_longest_is_next(tmp_path: Path) -> None:
    orders = [
        order("ord-1", "2026-03-27T10:00:00Z"),
        order("ord-2", "2026-03-27T09:00:00Z", collected_at="2026-03-27T09:30:00Z"),
        order("ord-3", "2026-03-27T09:15:00Z"),
        order("ord-4", None),
    ]

    assert next_order(tmp_path, orders, "loc-harbour") == "ord-3"


def test_an_unknown_location_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ParcelDeskError):
        next_order(tmp_path, [], "loc-nowhere")
