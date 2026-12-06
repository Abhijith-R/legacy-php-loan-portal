"""API-level characterization tests.

Golden values were captured from the live legacy app (api.php on php -S).
The modern API uses REST paths instead of ?action= params and returns
{"detail": ...} errors instead of the legacy's three inconsistent shapes —
business values (emi, rate, total, outstanding, late_fee) must match exactly.
"""

from datetime import date, timedelta

import pytest

from app.services import emi as emi_svc


def _payload(i: int, amount: float, months: int) -> dict:
    return {
        "name": f"Char Test {i}",
        "phone": f"98765{i:05d}",
        "pan": f"CHAR{i:06d}"[:10],
        "amount": amount,
        "months": months,
    }


def _expected_due(months: int) -> str:
    return emi_svc.add_months_clamped(date.today(), months).isoformat()


# ---------------------------------------------------------------- apply ---

@pytest.mark.parametrize("amount,months,rate,emi_v,total", [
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
])
def test_apply_matches_legacy_golden_values(client, amount, months, rate, emi_v, total):
    r = client.post("/loans", json=_payload(abs(hash((amount, months))) % 99999 + 1, amount, months))
    assert r.status_code == 201, r.text
    body = r.json()
    assert isinstance(body["loan_id"], int)
    assert body["emi"] == emi_v
    assert body["rate"] == rate
    assert body["total"] == total
    assert body["due_date"] == _expected_due(months)


def test_apply_reuses_existing_customer_by_pan(client):
    p = _payload(1, 25000, 12)
    r1 = client.post("/loans", json=p)
    p2 = dict(p, name="Different Name")
    r2 = client.post("/loans", json=p2)
    assert r1.status_code == r2.status_code == 201
    assert r1.json()["customer_id"] == r2.json()["customer_id"]


def test_apply_validation_errors(client):
    base = _payload(1, 25000, 12)
    cases = [
        {**base, "name": ""},                 # blank name
        {k: v for k, v in base.items() if k != "name"},   # missing name
        {**base, "phone": "123"},             # too short
        {**base, "pan": "SHORT"},             # not 10 chars
        {**base, "amount": 4999},             # below min
        {**base, "amount": 500001},           # above max
        {**base, "months": 2},                # below min tenure
        {**base, "months": 61},               # above max tenure
    ]
    for payload in cases:
        r = client.post("/loans", json=payload)
        assert r.status_code == 422, (payload, r.text)


def test_apply_requires_json_body(client):
    r = client.post("/loans", data={"name": "x"})   # form post — JSON only now
    assert r.status_code == 422


# --------------------------------------------------------------- status ---

def test_status_seeded_loan_matches_legacy(client):
    """Loan #3 = Mohammed Irfan's 150k loan — golden from legacy status API."""
    r = client.get("/loans/3")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["id"] == 3
    assert j["principal"] == 150000.0
    assert j["rate"] == 21.5
    assert j["tenure_months"] == 36
    assert j["emi"] == 5452.44
    assert j["outstanding"] == 112500.0
    assert j["status"] == "active"
    assert j["due_date"] == "2022-08-03"
    assert j["customer"] == {
        "name": "Mohammed Irfan", "phone": "9812345678", "pan": "ZZZZZ9999Z",
    }
    expected_days = (date.today() - date(2022, 8, 3)).days
    assert j["days_late"] == expected_days
    # late_fee verified by formula in test_business_logic; here check wiring
    expected_late = emi_svc.late_fee(112500.0, expected_days)
    assert j["late_fee"] == pytest.approx(expected_late, abs=0.005)


def test_status_closed_loan_has_zero_late_fee(client):
    r = client.get("/loans/1")   # seeded closed loan
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "closed"
    assert j["late_fee"] == 0.0


def test_status_not_found(client):
    r = client.get("/loans/99999")
    assert r.status_code == 404
    assert "loan not found" in r.json()["detail"]


def test_status_bad_id_is_422(client):
    # legacy returned 400 {"error":"bad id"} for non-numeric; FastAPI path
    # validation returns 422 — documented deviation.
    r = client.get("/loans/abc")
    assert r.status_code == 422


# ----------------------------------------------------------------- pay ---

def test_pay_reduces_outstanding(client):
    r = client.post("/loans/2/payments", json={"amount": 1000})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["loan_id"] == 2
    assert j["outstanding"] == pytest.approx(63000.0)
    assert j["status"] == "active"


def test_pay_closes_loan_when_paid_off(client):
    r = client.post("/loans/2/payments", json={"amount": 64000})
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "closed"
    assert j["outstanding"] == 0.0
    # and it shows up closed in status
    s = client.get("/loans/2").json()
    assert s["status"] == "closed"
    assert s["closed_on"] is not None


def test_pay_rejects_nonpositive_amount(client):
    # legacy accepted negatives (balance-inflation bug); modern requires > 0
    for bad in (0, -500):
        r = client.post("/loans/2/payments", json={"amount": bad})
        assert r.status_code == 422


def test_pay_missing_loan_404(client):
    r = client.post("/loans/99999/payments", json={"amount": 100})
    assert r.status_code == 404
    assert "loan not found" in r.json()["detail"]


def test_pay_writes_payments_row(client):
    client.post("/loans/2/payments", json={"amount": 500})
    from app import db
    rows = db.query("SELECT * FROM payments WHERE loan_id = 2 AND amount = 500")
    assert len(rows) == 1


# ------------------------------------------------------------ loan list ---

def test_list_loans_returns_seeded_data(client):
    r = client.get("/loans")
    assert r.status_code == 200
    loans = r.json()
    assert len(loans) == 5
    # id DESC like legacy
    assert [l["id"] for l in loans] == [5, 4, 3, 2, 1]
    irfan = next(l for l in loans if l["id"] == 3)
    assert irfan["name"] == "Mohammed Irfan"
    assert irfan["late_fee"] > 0  # overdue seeded loan


# ------------------------------------------------------------- PII log ----

def test_audit_log_is_pii_redacted(client):
    payload = {
        "name": "Ramesh Kumar",
        "phone": "9845012345",
        "pan": "NEWPII1234",   # not in seed data -> triggers the audit event
        "amount": 25000,
        "months": 12,
    }
    r = client.post("/loans", json=payload)
    assert r.status_code == 201

    log_file = client.test_log_dir / "audit.log"
    assert log_file.exists()
    content = log_file.read_text()

    # raw PII must never appear
    assert "Ramesh Kumar" not in content
    assert "9845012345" not in content
    assert "NEWPII1234" not in content

    # redacted forms must appear
    assert "Ramesh ***" in content
    assert "******2345" in content
    assert "NEW*****34" in content
