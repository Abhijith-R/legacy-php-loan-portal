"""Application settings.

Paths are resolved lazily (per call) so tests can point the app at a temp DB
and log dir via environment variables without re-importing modules.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Business constants — preserved verbatim from legacy config.php / api.php.
APP_NAME = "QuickLoan Express Portal"
MIN_LOAN_AMOUNT = 5000
MAX_LOAN_AMOUNT = 500000
MIN_TENURE_MONTHS = 3
MAX_TENURE_MONTHS = 60

# Interest tiers by principal amount (annual %).
RATE_TIER_1_MAX = 25_000
RATE_TIER_1 = 14.5
RATE_TIER_2_MAX = 100_000
RATE_TIER_2 = 18.0
RATE_TIER_3 = 21.5

# Late-fee constants (Rs. 50/week flat vs 2%/month-equivalent, whichever larger).
LATE_FEE_WEEKLY = 50
LATE_FEE_MONTHLY_PCT = 0.02
DAYS_PER_WEEK = 7
AVG_DAYS_PER_MONTH = 30.4


def db_path() -> Path:
    return Path(os.environ.get("LOAN_API_DB", BASE_DIR / "loans.db"))


def log_dir() -> Path:
    return Path(os.environ.get("LOAN_API_LOG_DIR", BASE_DIR / "logs"))
