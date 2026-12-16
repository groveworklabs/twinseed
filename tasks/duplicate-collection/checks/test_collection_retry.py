"""A retried collection is the same collection, not a second one."""

from datetime import UTC, datetime
from pathlib import Path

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
        }
    ],
}
AT = datetime(2026, 3, 28, 9, 30, tzinfo=UTC)


def test_a_retried_collection_returns_the_collected_order(tmp_path: Path) -> None:
    with open_database(tmp_path / "shop.sqlite3") as connection:
        load_seed(connection, SEED)
        first = collect_order(connection, "ord-1", AT)
        retry = collect_order(connection, "ord-1", AT)

    assert retry == first
    assert retry["collected_at"] == "2026-03-28T09:30:00Z"
