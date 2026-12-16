# List the orders ready on a location's own calendar day

`parcel_desk.orders.orders_ready_on(connection, location_id, day)` should list a location's orders that became ready on `day`, a calendar day on that location's own clock.

It uses the UTC date instead. At Orchard Lane Café, in Toronto, an order that becomes ready at 21:00 on 27 March is listed under 28 March, because it is already 28 March in UTC.

Make `orders_ready_on` use the location's calendar day, from midnight to midnight on its own clock, including on the days its clocks change. Keep the order `list_orders` gives, and keep refusing an unknown location.

`python -m pytest tests/test_ready_on_day.py` runs the public test.
