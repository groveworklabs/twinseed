"""A return receipt's Part line, and everything the receipts already showed."""

import sqlite3
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from parcel_desk import ParcelDeskError
from parcel_desk.db import open_database
from parcel_desk.receipts import render_receipt, render_return_receipt
from parcel_desk.returns import record_return
from parcel_desk.seed import load_seed

SEED = {
    "locations": [
        {
            "location_id": "loc-orchard",
            "name": "Orchard Lane Café",
            "time_zone": "America/Toronto",
        }
    ],
    "orders": [
        {
            "order_id": f"ord-{number}",
            "location_id": "loc-orchard",
            "status": "ready",
            "placed_at": "2026-03-27T14:00:00Z",
            "ready_at": "2026-03-27T18:15:00Z",
            "collected_at": "2026-03-28T13:05:00Z",
        }
        for number in (1, 2, 3)
    ],
}
RETURNED_AT = datetime.fromisoformat("2026-04-02T15:30:00Z")


def receipt_for(order_id: str, reason: str, part: str) -> str:
    return (
        "Parcel Desk return receipt\n"
        f"Order: {order_id}\n"
        "Location: Orchard Lane Café (America/Toronto)\n"
        "Collected: 2026-03-28T09:05:00-04:00\n"
        "Returned: 2026-04-02T11:30:00-04:00\n"
        f"Reason: {reason}\n"
        f"Part: {part}\n"
    )


@pytest.fixture
def connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """A shop with three collected orders and nothing returned yet."""
    with open_database(tmp_path / "shop.sqlite3") as connection:
        load_seed(connection, SEED)
        yield connection


def test_a_whole_order_return_says_so(connection: sqlite3.Connection) -> None:
    record_return(connection, "ord-1", "Not needed", at=RETURNED_AT)

    assert render_return_receipt(connection, "ord-1") == receipt_for(
        "ord-1", "Not needed", "whole order"
    )


def test_the_part_is_shown_as_recorded(connection: sqlite3.Connection) -> None:
    part = "Box 2 of 3 — crème brûlée dishes"
    record_return(connection, "ord-2", "Chipped", part=part, at=RETURNED_AT)

    assert render_return_receipt(connection, "ord-2") == receipt_for(
        "ord-2", "Chipped", part
    )


def test_an_order_not_returned_has_no_return_receipt(
    connection: sqlite3.Connection,
) -> None:
    for order_id in ("ord-3", "ord-404"):
        with pytest.raises(ParcelDeskError):
            render_return_receipt(connection, order_id)


def test_the_collection_receipt_is_unchanged(connection: sqlite3.Connection) -> None:
    record_return(connection, "ord-1", "Not needed", part="Lid", at=RETURNED_AT)

    assert render_receipt(connection, "ord-1") == (
        "Parcel Desk collection receipt\n"
        "Order: ord-1\n"
        "Location: Orchard Lane Café (America/Toronto)\n"
        "Placed: 2026-03-27T10:00:00-04:00\n"
        "Ready: 2026-03-27T14:15:00-04:00\n"
        "Collected: 2026-03-28T09:05:00-04:00\n"
    )
