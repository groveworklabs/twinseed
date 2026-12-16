"""The VAT in a price is to the nearest minor unit, and a half rounds up."""

from parcel_desk.money import vat_included


def test_every_half_rounds_up() -> None:
    # At 20% the VAT is a sixth of the price: a half whenever price = 6k + 3.
    for gross, vat in [(3, 1), (15, 3), (27, 5), (999, 167), (123_456_783, 20_576_131)]:
        assert vat_included(gross, 20) == vat, gross


def test_other_amounts_round_to_the_nearest_unit() -> None:
    cases = [
        ((1, 20), 0),  # 0.17p
        ((1000, 20), 167),  # 166.67p
        ((1001, 20), 167),  # 166.83p
        ((1004, 20), 167),  # 167.33p
        ((1000, 5), 48),  # 47.62p
        ((1050, 5), 50),  # 50p exactly
    ]
    for (gross, percent), vat in cases:
        assert vat_included(gross, percent) == vat, (gross, percent)


def test_no_rate_or_no_price_holds_no_vat() -> None:
    assert vat_included(1000, 0) == 0
    assert vat_included(0, 20) == 0


def test_the_vat_is_in_whole_minor_units() -> None:
    for gross in (3, 999, 1000):
        assert type(vat_included(gross, 20)) is int, gross
