"""Orders still returnable at a moment, on the location's own clock."""

from datetime import datetime
from pathlib import Path

from parcel_desk.db import open_database
from parcel_desk.returns import returnable_orders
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
        # Collected at 22:00 on 27 March in Toronto: already 28 March in UTC.
        {
            "order_id": "ord-1",
            "location_id": "loc-orchard",
            "status": "ready",
            "placed_at": "2026-03-27T14:00:00Z",
            "ready_at": "2026-03-27T18:00:00Z",
            "collected_at": "2026-03-28T02:00:00Z",
        }
    ],
}


def test_an_evening_collections_window_closes_at_local_midnight(
    tmp_path: Path,
) -> None:
    def returnable(at: str) -> list[str | None]:
        with open_database(tmp_path / "shop.sqlite3") as connection:
            found = returnable_orders(
                connection, "loc-orchard", datetime.fromisoformat(at)
            )
        return [order["order_id"] for order in found]

    with open_database(tmp_path / "shop.sqlite3") as connection:
        load_seed(connection, SEED)

    # The window closes at midnight starting 11 April in Toronto.
    assert returnable("2026-04-10T23:59:59-04:00") == ["ord-1"]
    assert returnable("2026-04-11T00:00:00-04:00") == []
