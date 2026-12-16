"""The VAT in a price, in whole minor units."""

from parcel_desk.money import vat_included


def test_the_vat_in_a_price_rounds_a_half_up() -> None:
    # £9.99 at 20% holds 166.5p of VAT.
    assert vat_included(999, 20) == 167
