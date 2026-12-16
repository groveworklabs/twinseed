# Return None when a pickup queue is empty

`parcel_desk.orders.next_to_collect(connection, location_id)` gives the order that has waited longest at a location: ready, and not yet collected. Its documentation promises `None` when no order is waiting, but it raises `IndexError` instead, for example at a location whose ready orders have all been collected.

Make `next_to_collect` return `None` whenever the location's pickup queue is empty, and keep refusing an unknown location.

`python -m pytest tests/test_pickup_queue.py` runs the public test.
