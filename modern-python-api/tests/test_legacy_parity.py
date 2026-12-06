"""Optional live-parity check against the legacy PHP server.

Skipped unless LEGACY_BASE_URL is set, e.g.:

    LEGACY_BASE_URL=http://localhost:8000 pytest tests/test_legacy_parity.py

Requires the PHP app running (`php -S localhost:8000` in the repo root with a
seeded loans.db) and the modern test DB seeded via the `client` fixture.
"""

import os

import pytest

LEGACY_BASE_URL = os.environ.get("LEGACY_BASE_URL", "").rstrip("/")
pytestmark = pytest.mark.skipif(not LEGACY_BASE_URL, reason="LEGACY_BASE_URL not set")

PARITY_PAYLOAD = {
    "name": "Parity Check",
    "phone": "9000007777",
    "pan": "PARITY1234",
    "amount": 80000,
    "months": 24,
}


def test_apply_parity(client):
    import httpx

    with httpx.Client(base_url=LEGACY_BASE_URL, timeout=10) as legacy:
        r_old = legacy.post("/api.php?action=apply", json=PARITY_PAYLOAD)
    r_new = client.post("/loans", json=PARITY_PAYLOAD)

    assert r_old.status_code == 201
    assert r_new.status_code == 201
    old, new = r_old.json(), r_new.json()
    # business fields must match exactly
    assert new["emi"] == pytest.approx(old["emi"], abs=0.005)
    assert new["rate"] == old["rate"]
    assert new["total"] == pytest.approx(old["total"], abs=0.005)
    # due_date intentionally not compared: legacy strtotime overflows on
    # month-end days while the modern port clamps (documented deviation)


def test_status_parity(client):
    import httpx

    with httpx.Client(base_url=LEGACY_BASE_URL, timeout=10) as legacy:
        r_old = legacy.get("/api.php", params={"action": "status", "id": 3})
    r_new = client.get("/loans/3")

    assert r_old.status_code == 200 and r_new.status_code == 200
    old_loan, new = r_old.json()["loan"], r_new.json()
    for field in ("principal", "rate", "tenure_months", "emi", "outstanding"):
        assert float(new[field]) == pytest.approx(float(old_loan[field])), field
    for field in ("status", "due_date", "created_on"):
        assert new[field] == old_loan[field], field
    assert new["customer"]["name"] == old_loan["name"]
    assert new["customer"]["phone"] == old_loan["phone"]
    assert new["customer"]["pan"] == old_loan["pan"]
    assert new["days_late"] == r_old.json()["days_late"]
    assert new["late_fee"] == pytest.approx(r_old.json()["late_fee"], abs=0.005)
