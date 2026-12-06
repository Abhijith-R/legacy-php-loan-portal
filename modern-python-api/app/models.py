"""Pydantic v2 schemas — input validation replaces the legacy isset() checks."""

from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from . import config

_DIGITS_RE = re.compile(r"\D+")


class LoanApplicationIn(BaseModel):
    name: str
    phone: str = Field(min_length=10, description="Raw length >= 10, digits extracted")
    pan: str
    amount: float = Field(ge=config.MIN_LOAN_AMOUNT, le=config.MAX_LOAN_AMOUNT)
    months: int = Field(ge=config.MIN_TENURE_MONTHS, le=config.MAX_TENURE_MONTHS)

    @field_validator("name")
    @classmethod
    def name_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v

    @field_validator("phone")
    @classmethod
    def phone_to_digits(cls, v: str) -> str:
        digits = _DIGITS_RE.sub("", v)
        if len(digits) < 10:
            raise ValueError("phone must contain at least 10 digits")
        return digits

    @field_validator("pan")
    @classmethod
    def pan_normalize(cls, v: str) -> str:
        v = v.strip().upper()
        if len(v) != 10:
            raise ValueError("PAN must be 10 characters")
        return v


class LoanApplicationOut(BaseModel):
    loan_id: int
    customer_id: int
    emi: float
    rate: float
    total: float
    due_date: str


class PaymentIn(BaseModel):
    amount: float = Field(gt=0, description="Must be positive (legacy accepted negatives — fixed)")


class PaymentOut(BaseModel):
    loan_id: int
    outstanding: float
    status: str


class LoanStatusOut(BaseModel):
    id: int
    customer_id: int
    principal: float
    rate: float
    tenure_months: int
    emi: float
    outstanding: float
    status: str
    due_date: Optional[str]
    closed_on: Optional[str]
    created_on: str
    days_late: int
    late_fee: float
    customer: dict


class LoanListItem(BaseModel):
    id: int
    name: str
    phone: str
    principal: float
    rate: float
    tenure_months: int
    emi: float
    outstanding: float
    status: str
    due_date: Optional[str]
    days_late: int
    late_fee: float
