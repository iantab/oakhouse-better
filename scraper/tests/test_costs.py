import pytest

import build


@pytest.mark.parametrize("text, fee", [
    ("¥55,000 (tax incl.)", 55000),
    ("50,000 yen(Excluding tax)", 55000),
    ("15,000 yen(Excluding tax)", 16500),
    ("50,000 yen (tax excluded)", 55000),
    ("1 month of rent", None),
    ("¥55,000 (50,000 yen + tax)", 55000),
    ("¥55,000 (50,000 + tax)", 55000),
    ("50,000 + tax (55,000 yen)", 55000),
    ("¥55,000 (tax incl.), key 500 yen + tax", 55000),
    ("50,000 yen (10% tax excluded)", 55000),
    ("50,000 yen + tax, 30 days notice", 55000),
    ("(tax excluded) 50,000 yen", 55000),
    ("Free, no charge", 0),  # stated, so not missing data
    ("Free of charge.", 0),
    ("Free under 1 year, otherwise 1 month of rent", None),
    ("-", None),
    ("", None),
])
def test_move_out_fee_includes_tax(text, fee):
    assert build.move_out_fee({"building": {"Cancellation fee (moving out fee)": text}}) == fee


def test_no_move_out_fee():
    assert build.move_out_fee({"building": {}}) is None


def test_initial_cost():
    fees = {"Key money": "1month", "Estimated initial cost": "¥413,700 ※）Estimate based on a contract date of the first day of the month."}
    assert build.initial_cost({"fees": fees}) == 413700
    assert build.initial_cost({"fees": {"Key money": "1month"}}) is None
    assert build.initial_cost({}) is None  # flexible leases have a contract fee instead
