# Round the VAT in a price half up

`parcel_desk.money.vat_included(gross, percent)` gives the VAT included in `gross`, a price that includes VAT at `percent`. Amounts are whole minor units of the location's currency, such as pence, as `int`.

The result should be the nearest minor unit, with a half rounding up. It rounds a half to the nearest even unit instead: the VAT in £9.99 at 20% is 166.5p, and it gives 166p where the rule gives 167p.

Make `vat_included` round a half up. Keep every other result as it is, and keep returning whole minor units as an `int`.

`python -m pytest tests/test_vat.py` runs the public test.
