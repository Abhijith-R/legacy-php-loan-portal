"""PII-redacted audit logging.

Legacy `config.php::log_pii()` wrote raw name/phone/PAN to a web-accessible
`app.log`. This module keeps an audit trail but stores only masked values.
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from ..config import log_dir

_audit_logger: Optional[logging.Logger] = None


def _logger() -> logging.Logger:
    global _audit_logger
    if _audit_logger is None:
        log_dir().mkdir(parents=True, exist_ok=True)
        logger = logging.getLogger("loan_api.audit")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        handler = logging.FileHandler(log_dir() / "audit.log")
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)
        _audit_logger = logger
    return _audit_logger


def reset_logger_for_tests() -> None:
    """Drop cached logger + handlers so a new LOAN_API_LOG_DIR takes effect."""
    global _audit_logger
    logger = logging.getLogger("loan_api.audit")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    _audit_logger = None


# --- redaction helpers (unit-tested directly) ---

def redact_name(name: str) -> str:
    """'Ramesh Kumar' -> 'Ramesh ***'"""
    parts = name.strip().split()
    if not parts:
        return "***"
    return f"{parts[0]} ***"


def redact_phone(phone: str) -> str:
    """'9845012345' -> '******2345'"""
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) <= 4:
        return "*" * len(digits)
    return "*" * (len(digits) - 4) + digits[-4:]


def redact_pan(pan: str) -> str:
    """'ABCDE1234F' -> 'ABC*****4F'  (first 3 + last 2 kept)."""
    pan = pan.strip().upper()
    if len(pan) <= 5:
        return "*" * len(pan)
    return pan[:3] + "*" * (len(pan) - 5) + pan[-2:]


def log_loan_application(name: str, phone: str, pan: str, client_ip: str) -> None:
    """Record a loan-application audit event — redacted PII only."""
    event = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "event": "loan_application",
        "name": redact_name(name),
        "phone": redact_phone(phone),
        "pan": redact_pan(pan),
        "ip": client_ip,
    }
    _logger().info(json.dumps(event, separators=(",", ":")))
