"""Business math — ported 1:1 from the legacy PHP app.

PHP's round() rounds half away from zero on the double value. We reproduce that
with Decimal(repr(x)) + ROUND_HALF_UP so golden characterization values match.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from .. import config


def php_round2(value: float) -> float:
    """Equivalent of PHP round($v, 2) for positive amounts."""
    return float(Decimal(repr(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def rate_for_amount(amount: float) -> float:
    """Interest tier by principal — same thresholds as api.php."""
    if amount <= config.RATE_TIER_1_MAX:
        return config.RATE_TIER_1
    if amount <= config.RATE_TIER_2_MAX:
        return config.RATE_TIER_2
    return config.RATE_TIER_3


def emi_for(principal: float, annual_rate: float, months: int) -> float:
    """Reducing-balance EMI — same formula as api.php / index.php::calc_emi."""
    if months <= 0:
        months = 12  # legacy guard, preserved
    monthly_rate = (annual_rate / 100) / 12
    if monthly_rate == 0:
        emi = principal / months
    else:
        emi = principal * monthly_rate / (1 - pow(1 + monthly_rate, -months))
    return php_round2(emi)


def total_payable(emi: float, months: int) -> float:
    return php_round2(emi * months)


def add_months_clamped(d: date, months: int) -> date:
    """d + months, clamping the day to the target month's length.

    NOTE: legacy used strtotime('+N months'), which *overflows* (Jan 31 + 1
    month -> Mar 3). Clamping is the deliberate modernization here.
    """
    month_index = d.month - 1 + months
    year = d.year + month_index // 12
    month = month_index % 12 + 1
    # days in target month
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    last_day = (next_month - timedelta(days=1)).day
    return date(year, month, min(d.day, last_day))


def days_overdue(due_date: date, today: date | None = None) -> int:
    today = today or date.today()
    return max(0, (today - due_date).days)


def late_fee(outstanding: float, overdue_days: int) -> float:
    """Late fee — api.php formula: max(weekly flat, monthly-equivalent).

    weekly  = ceil(days/7) * 50
    monthly = round(outstanding * 0.02 / 4.33, 2) * ceil(days/30.4)
    """
    if overdue_days <= 0:
        return 0.0
    weekly = math.ceil(overdue_days / config.DAYS_PER_WEEK) * config.LATE_FEE_WEEKLY
    # Mirrors the PHP expression exactly:
    #   round(outstanding * 0.02 / 4.33, 2) * ceil(days / 30.4)
    per_month = php_round2(outstanding * config.LATE_FEE_MONTHLY_PCT / 4.33)
    monthly_equiv = per_month * math.ceil(overdue_days / config.AVG_DAYS_PER_MONTH)
    return float(max(weekly, monthly_equiv))
