"""Loan endpoints — modern equivalents of api.php actions.

Legacy -> modern mapping:
  POST api.php?action=apply          -> POST /loans
  GET  api.php?action=status&id=N    -> GET  /loans/{id}
  POST api.php?action=pay            -> POST /loans/{id}/payments
  index.php loan table               -> GET  /loans
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Request

from .. import db
from ..models import (
    LoanApplicationIn,
    LoanApplicationOut,
    LoanListItem,
    LoanStatusOut,
    PaymentIn,
    PaymentOut,
)
from ..services import audit, emi as emi_svc

router = APIRouter(prefix="/loans", tags=["loans"])


def _enrich_loan(row, today: date) -> dict:
    """Attach days_late / late_fee exactly as the legacy endpoints computed them."""
    due = date.fromisoformat(row["due_date"]) if row["due_date"] else today
    days = emi_svc.days_overdue(due, today)
    late = emi_svc.late_fee(row["outstanding"], days) if row["status"] == "active" else 0.0
    return {"days_late": days, "late_fee": late}


@router.post("", status_code=201, response_model=LoanApplicationOut)
def apply_loan(body: LoanApplicationIn, request: Request) -> LoanApplicationOut:
    """Equivalent of api.php?action=apply.

    Differences from legacy: bounds/format checks happen in Pydantic *before*
    any DB write (legacy inserted the customer first, then rejected bad
    amounts), JSON body only, and the audit event is PII-redacted.
    """
    existing = db.query_one("SELECT id FROM customers WHERE pan = ?", (body.pan,))
    if existing:
        customer_id = existing["id"]
    else:
        client_ip = request.client.host if request.client else "unknown"
        audit.log_loan_application(body.name, body.phone, body.pan, client_ip)
        customer_id = db.execute(
            "INSERT INTO customers (name, phone, pan) VALUES (?, ?, ?)",
            (body.name, body.phone, body.pan),
        )

    rate = emi_svc.rate_for_amount(body.amount)
    emi = emi_svc.emi_for(body.amount, rate, body.months)
    total = emi_svc.total_payable(emi, body.months)
    due = emi_svc.add_months_clamped(date.today(), body.months).isoformat()

    loan_id = db.execute(
        """INSERT INTO loans
             (customer_id, principal, rate, tenure_months, emi, outstanding,
              status, due_date)
           VALUES (?, ?, ?, ?, ?, ?, 'active', ?)""",
        (customer_id, body.amount, rate, body.months, emi, body.amount, due),
    )

    return LoanApplicationOut(
        loan_id=loan_id, customer_id=customer_id,
        emi=emi, rate=rate, total=total, due_date=due,
    )


@router.get("", response_model=list[LoanListItem])
def list_loans() -> list[LoanListItem]:
    """JSON equivalent of the index.php loan table (latest 100, id DESC)."""
    today = date.today()
    rows = db.query(
        """SELECT l.id, l.principal, l.rate, l.tenure_months, l.emi,
                  l.outstanding, l.status, l.due_date, c.name, c.phone
           FROM loans l JOIN customers c ON c.id = l.customer_id
           ORDER BY l.id DESC LIMIT 100"""
    )
    return [
        LoanListItem(
            id=r["id"], name=r["name"], phone=r["phone"],
            principal=r["principal"], rate=r["rate"],
            tenure_months=r["tenure_months"], emi=r["emi"],
            outstanding=r["outstanding"], status=r["status"],
            due_date=r["due_date"], **_enrich_loan(r, today),
        )
        for r in rows
    ]


@router.get("/{loan_id}", response_model=LoanStatusOut)
def loan_status(loan_id: int) -> LoanStatusOut:
    """Equivalent of api.php?action=status&id=N."""
    row = db.query_one(
        """SELECT l.*, c.name AS c_name, c.phone AS c_phone, c.pan AS c_pan
           FROM loans l JOIN customers c ON c.id = l.customer_id
           WHERE l.id = ?""",
        (loan_id,),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="loan not found")

    today = date.today()
    enriched = _enrich_loan(row, today)
    customer = {"name": row["c_name"], "phone": row["c_phone"], "pan": row["c_pan"]}
    return LoanStatusOut(
        id=row["id"], customer_id=row["customer_id"],
        principal=row["principal"], rate=row["rate"],
        tenure_months=row["tenure_months"], emi=row["emi"],
        outstanding=row["outstanding"], status=row["status"],
        due_date=row["due_date"], closed_on=row["closed_on"],
        created_on=row["created_on"], customer=customer, **enriched,
    )


@router.post("/{loan_id}/payments", response_model=PaymentOut)
def record_payment(loan_id: int, body: PaymentIn) -> PaymentOut:
    """Equivalent of api.php?action=pay — plus a real payments row.

    Legacy updated loans.outstanding directly and never wrote to the payments
    table; this writes both in one transaction. Amount must be > 0.
    """
    loan = db.query_one("SELECT outstanding, status FROM loans WHERE id = ?", (loan_id,))
    if loan is None:
        raise HTTPException(status_code=404, detail="loan not found")

    new_outstanding = round(loan["outstanding"] - body.amount, 2)
    new_status = "closed" if new_outstanding <= 0 else loan["status"]
    stored_outstanding = max(new_outstanding, 0.0)
    # stamp closed_on only on the transition into 'closed'
    closed_on = (
        date.today().isoformat()
        if new_status == "closed" and loan["status"] != "closed"
        else None
    )

    conn = db.connect()
    try:
        conn.execute("BEGIN")
        conn.execute(
            "INSERT INTO payments (loan_id, amount, note) VALUES (?, ?, ?)",
            (loan_id, body.amount, "api payment"),
        )
        if closed_on:
            conn.execute(
                "UPDATE loans SET outstanding = ?, status = ?, closed_on = ? WHERE id = ?",
                (stored_outstanding, new_status, closed_on, loan_id),
            )
        else:
            conn.execute(
                "UPDATE loans SET outstanding = ?, status = ? WHERE id = ?",
                (stored_outstanding, new_status, loan_id),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return PaymentOut(loan_id=loan_id, outstanding=stored_outstanding, status=new_status)
