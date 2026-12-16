"""Orders ready on a calendar day, on the location's own clock."""

from datetime import date
from pathlib import Path

from parcel_desk.db import open_database
from parcel_desk.orders import orders_ready_on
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
        # Ready at 11:00 on 27 March in Toronto.
        {
            "order_id": "ord-1",
            "location_id": "loc-orchard",
            "status": "ready",
            "placed_at": "2026-03-27T13:00:00Z",
            "ready_at": "2026-03-27T15:00:00Z",
        },
        # Ready at 21:00 on 27 March in Toronto: already 28 March in UTC.
        {
            "order_id": "ord-2",
            "location_id": "loc-orchard",
            "status": "ready",
            "placed_at": "2026-03-27T14:00:00Z",
            "ready_at": "2026-03-28T01:00:00Z",
        },
    ],
}


def test_an_evening_order_is_ready_on_its_local_day(tmp_path: Path) -> None:
    with open_database(tmp_path / "shop.sqlite3") as connection:
        load_seed(connection, SEED)
        on_27th = orders_ready_on(connection, "loc-orchard", date(2026, 3, 27))
        on_28th = orders_ready_on(connection, "loc-orchard", date(2026, 3, 28))

    assert [order["order_id"] for order in on_27th] == ["ord-1", "ord-2"]
    assert on_28th == []
