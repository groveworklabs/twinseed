# Treat a retried collection as the same collection

The pickup counter's tablet sends a collection again when it loses the response, so `parcel_desk.orders.collect_order(connection, order_id, at)` can be called twice for one collection. Today the second call is refused as already collected, and the tablet shows an error for a collection that went through.

When an order was already collected at the same moment `at`, treat the call as a retry of that collection: return the order as it is and record nothing new. The same moment may be written on another clock, with another UTC offset.

A collection at any other moment, or with no `at`, is still refused once the order has been collected, and every other refusal stays as it is.

`python -m pytest tests/test_collection_retry.py` runs the public test.
