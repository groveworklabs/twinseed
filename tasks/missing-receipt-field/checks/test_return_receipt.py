"""A return receipt says what came back."""

from datetime import datetime
from pathlib import Path

from parcel_desk.db import open_database
from parcel_desk.receipts import render_return_receipt
from parcel_desk.returns import record_return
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
            "placed_at": "2026-03-28T09:00:00Z",
            "ready_at": "2026-03-29T01:30:00Z",
            "collected_at": "2026-03-29T09:15:00Z",
        }
    ],
}


def test_a_part_return_receipt_names_the_part(tmp_path: Path) -> None:
    with open_database(tmp_path / "shop.sqlite3") as connection:
        load_seed(connection, SEED)
        record_return(
            connection,
            "ord-1",
            "Wrong size",
            part="1 of 2 parcels",
            at=datetime.fromisoformat("2026-04-01T10:00:00Z"),
        )
        receipt = render_return_receipt(connection, "ord-1")

    assert receipt == (
        "Parcel Desk return receipt\n"
        "Order: ord-1\n"
        "Location: Harbour Street (Europe/London)\n"
        "Collected: 2026-03-29T10:15:00+01:00\n"
        "Returned: 2026-04-01T11:00:00+01:00\n"
        "Reason: Wrong size\n"
        "Part: 1 of 2 parcels\n"
    )
