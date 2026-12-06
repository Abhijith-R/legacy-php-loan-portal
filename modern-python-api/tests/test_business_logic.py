"""Pure-function characterization — golden values captured from the PHP app.

Sources:
  - EMI/rate/total/due_date: live responses from api.php?action=apply
  - late_fee: api.php?action=status&id=3 output + manual PHP formula checks
  - rounding: PHP round($v, 2) semantics (half away from zero)
"""

from datetime import date

import pytest

from app.services import emi


# (amount, months, expected_rate, expected_emi, expected_total)
GOLDEN_APPLICATIONS = [
    (5000,   12, 14.5,  450.11,   5401.32),
    (25000,  12, 14.5, 2250.56,  27006.72),
    (25001,  12, 18.0, 2292.09,  27505.08),
    (80000,  12, 18.0, 7334.40,  88012.80),
    (100000, 12, 18.0, 9168.00, 110016.00),
    (100001, 12, 21.5, 9335.48, 112025.76),
    (500000, 12, 21.5, 46676.95, 560123.40),
    (25000,   6, 14.5, 4344.65,  26067.90),
    (25000,  24, 14.5, 1206.24,  28949.76),
    (25000,   3, 14.5, 8535.53,  25606.59),
    (25000,  60, 14.5,  588.21,  35292.60),
]


@pytest.mark.parametrize("amount,months,rate,emi_v,total", GOLDEN_APPLICATIONS)
def test_emi_matches_legacy(amount, months, rate, emi_v, total):
    assert emi.rate_for_amount(amount) == rate
    assert emi.emi_for(amount, rate, months) == emi_v
    assert emi.total_payable(emi_v, months) == total


def test_rate_tier_boundaries():
    assert emi.rate_for_amount(5000) == 14.5
    assert emi.rate_for_amount(25000) == 14.5
    assert emi.rate_for_amount(25000.01) == 18.0
    assert emi.rate_for_amount(100000) == 18.0
    assert emi.rate_for_amount(100000.01) == 21.5
    assert emi.rate_for_amount(500000) == 21.5


# late_fee(outstanding, days_overdue) goldens — computed with the legacy
# api.php formula: max(ceil(d/7)*50, round(out*0.02/4.33,2)*ceil(d/30.4))
@pytest.mark.parametrize("outstanding,days,expected", [
    (112500.0, 1586, 27540.39),   # seeded loan #3 observed live (days_late=1586)
    (112500.0, 0,    0.0),
    (10000.0,  30,   250.0),      # weekly 5*50=250 beats monthly ~46.19
    (50000.0,  60,   461.90),     # monthly 230.95*2=461.90 beats weekly 450
    (0.0,      100,  750.0),      # weekly only when outstanding is 0
    (200000.0, 365,  12009.27),   # monthly path dominates long delinquency
    (64000.0,  1400, 13893.67),   # verified against PHP api.php formula
])
def test_late_fee_matches_legacy(outstanding, days, expected):
    assert emi.late_fee(outstanding, days) == pytest.approx(expected, abs=0.005)


def test_php_round2_matches_php_semantics():
    assert emi.php_round2(450.114) == 450.11
    assert emi.php_round2(450.115) == 450.12   # half away from zero
    assert emi.php_round2(9168.0) == 9168.0
    assert emi.php_round2(2292.085) == 2292.09  # verify against PHP below if unsure


def test_add_months_clamped_edges():
    # legacy strtotime('+1 month') would overflow Jan 31 -> Mar 3; we clamp
    assert emi.add_months_clamped(date(2023, 1, 31), 1) == date(2023, 2, 28)
    assert emi.add_months_clamped(date(2024, 1, 31), 1) == date(2024, 2, 29)  # leap
    assert emi.add_months_clamped(date(2026, 12, 6), 12) == date(2027, 12, 6)
    assert emi.add_months_clamped(date(2026, 11, 30), 3) == date(2027, 2, 28)


def test_days_overdue_floor():
    today = date(2026, 12, 6)
    assert emi.days_overdue(date(2022, 8, 3), today) == (today - date(2022, 8, 3)).days
    assert emi.days_overdue(today, today) == 0
    assert emi.days_overdue(date(2030, 1, 1), today) == 0  # future due -> 0
