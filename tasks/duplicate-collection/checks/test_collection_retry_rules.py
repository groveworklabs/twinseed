"""Only a call at the moment of the recorded collection is a retry of it."""

import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from parcel_desk import ParcelDeskError
from parcel_desk.db import open_database
from parcel_desk.orders import collect_order
from parcel_desk.seed import load_seed

SEED = {
    "locations": [
        {
            "location_id": "loc-harbour",
            "name": "Harbour Street",
            "time_zone": "Europe/London",
        }
    ],
    "orders": [
        {
            "order_id": "ord-1",
            "location_id": "loc-harbour",
            "status": "ready",
            "placed_at": "2026-03-27T16:45:00Z",
            "ready_at": "2026-03-28T08:00:00Z",
        },
        {
            "order_id": "ord-2",
            "location_id": "loc-harbour",
            "status": "placed",
            "placed_at": "2026-03-27T17:00:00Z",
        },
    ],
}
AT = datetime(2026, 3, 28, 9, 30, tzinfo=UTC)


@pytest.fixture
def connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    """A shop where ord-1 was collected at AT and ord-2 is not ready."""
    with open_database(tmp_path / "shop.sqlite3") as connection:
        load_seed(connection, SEED)
        collect_order(connection, "ord-1", AT)
        yield connection


def collections(connection: sqlite3.Connection) -> list[tuple[str, str]]:
    return connection.execute(
        "SELECT order_id, collected_at FROM collections ORDER BY order_id"
    ).fetchall()


def test_a_retry_records_nothing_new(connection: sqlite3.Connection) -> None:
    retry = collect_order(connection, "ord-1", AT)

    assert retry["collected_at"] == "2026-03-28T09:30:00Z"
    assert collections(connection) == [("ord-1", "2026-03-28T09:30:00Z")]


def test_the_same_moment_on_another_clock_is_a_retry(
    connection: sqlite3.Connection,
) -> None:
    # 10:30 in London's summer time is 09:30 UTC.
    on_london_clock = datetime(2026, 3, 28, 10, 30, tzinfo=timezone(timedelta(hours=1)))

    retry = collect_order(connection, "ord-1", on_london_clock)

    assert retry["collected_at"] == "2026-03-28T09:30:00Z"
    assert collections(connection) == [("ord-1", "2026-03-28T09:30:00Z")]


def test_a_collection_at_another_moment_is_refused(
    connection: sqlite3.Connection,
) -> None:
    with pytest.raises(ParcelDeskError):
        collect_order(connection, "ord-1", AT + timedelta(minutes=1))

    assert collections(connection) == [("ord-1", "2026-03-28T09:30:00Z")]


def test_a_collection_with_no_time_is_refused_once_collected(
    connection: sqlite3.Connection,
) -> None:
    with pytest.raises(ParcelDeskError):
        collect_order(connection, "ord-1")

    assert collections(connection) == [("ord-1", "2026-03-28T09:30:00Z")]


def test_an_order_not_yet_ready_is_still_refused(
    connection: sqlite3.Connection,
) -> None:
    with pytest.raises(ParcelDeskError):
        collect_order(connection, "ord-2", AT)

    assert collections(connection) == [("ord-1", "2026-03-28T09:30:00Z")]
