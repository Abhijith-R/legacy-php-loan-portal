# modern-python-api

Clean, modular Python **FastAPI + SQLite** re-implementation of the legacy
`legacy-php-loan-portal` PHP app. Behavior is pinned by pytest
characterization tests (`tests/test_characterization.py`) whose expected values
were captured from the live legacy app.

## Run

```bash
cd modern-python-api
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m app.seed            # creates loans.db with the same 5 sample loans
uvicorn app.main:app --reload --port 8001
```

API docs: http://localhost:8001/docs

## Layout

```
app/
  main.py          FastAPI app factory + router wiring
  config.py        settings (env-overridable DB path / log dir)
  db.py            sqlite3 connection + schema init (parameterized queries only)
  schema.sql       DDL — same tables as legacy seed.sql
  models.py        Pydantic v2 request/response schemas
  seed.py          seeds the same sample data as legacy seed.sql
  routers/loans.py HTTP endpoints
  services/
    emi.py         rate tiers, EMI math, late-fee math (Decimal/ROUND_HALF_UP)
    audit.py       PII-redacted audit logging
tests/
  conftest.py                  per-test fresh DB + TestClient
  test_characterization.py     golden values captured from the PHP app
  test_business_logic.py       pure-function goldens (EMI, late fee, rounding)
  test_legacy_parity.py        optional live parity check vs PHP server
```

## Endpoint mapping (legacy → modern)

| Legacy (api.php)                  | Modern                              |
|-----------------------------------|-------------------------------------|
| `POST ?action=apply`              | `POST /loans`                       |
| `GET  ?action=status&id=N`        | `GET  /loans/{id}`                  |
| `POST ?action=pay` `{loan_id,amount}` | `POST /loans/{id}/payments` `{amount}` |
| `index.php` loan table            | `GET  /loans` (JSON list)           |

## Intentional deviations from legacy (modernizations)

- **Parameterized queries everywhere** — no string interpolation.
- **Pydantic v2 validation** — bounds (`5000 ≤ amount ≤ 500000`,
  `3 ≤ months ≤ 60`, PAN exactly 10 chars) enforced at the schema layer →
  `422` instead of the legacy's mixed `400/422` error shapes.
- **PII redaction** — the audit log records `name`/`phone`/`PAN` only in masked
  form (see `services/audit.py`); raw PII is never written to disk.
- **Payment amount must be > 0** — legacy accepted negative amounts, which
  inflated `outstanding` (see `SECURITY-AUDIT.md` H2).
- **JSON bodies only** — legacy silently accepted form-encoded POSTs.
- **Due-date math clamps to month-end** — legacy `strtotime('+N months')`
  overflows (e.g. Jan 31 + 1 month → Mar 3); this uses calendar clamping.
- **No `_debug` field, no `ok` envelope** — standard REST responses; errors use
  FastAPI's `{"detail": ...}` shape.
- **Auth/CSRF/secrets**: unchanged scope — still none, matching legacy; tracked
  in `SECURITY-AUDIT.md` as follow-up work, not part of this benchmark port.
