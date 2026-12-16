"""The next order to collect, or None when nothing is waiting."""

from pathlib import Path

from parcel_desk.db import open_database
from parcel_desk.orders import next_to_collect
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
            "collected_at": "2026-03-28T09:30:00Z",
        }
    ],
}


def test_a_queue_whose_orders_were_all_collected_has_no_next(tmp_path: Path) -> None:
    with open_database(tmp_path / "shop.sqlite3") as connection:
        load_seed(connection, SEED)

        assert next_to_collect(connection, "loc-harbour") is None
