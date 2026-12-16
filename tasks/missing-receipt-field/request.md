# Show the returned part on the return receipt

`parcel_desk.receipts.render_return_receipt(connection, order_id)` renders the receipt for a returned order. A return records what came back, `part`, or `None` when the whole order came back, but the receipt leaves it out, so the customer's receipt for a partial return does not say which part was taken back.

Add a line `Part: <part>` after the `Reason:` line, with the part as it was recorded, or `Part: whole order` when the whole order came back. Leave every other line of the return receipt, and the collection receipt, as they are.

`python -m pytest tests/test_return_receipt.py` runs the public test.
