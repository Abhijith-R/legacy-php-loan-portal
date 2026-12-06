# API Reference — `api.php`

Base: served by `php -S` from the repo root. All responses are JSON
(`Content-Type: application/json`), but error shapes are **inconsistent by
design** — three different formats are in use.

There is **no authentication or authorization** on any endpoint.

## `GET /api.php?action=apply` — actually POST

Accepts `application/json` body **or** form-encoded `$_POST` (fallback when
JSON decode fails).

### Request body

| Field | Type | Validation |
|-------|------|------------|
| `name` | string | required, non-empty after trim |
| `phone` | string | required, ≥10 chars raw; non-digits stripped |
| `pan` | string | required, exactly 10 chars after upper+trim |
| `amount` | number | required; must be within `[$min_loan_amt, $max_loan_amt]` = [5000, 500000] |
| `months` | int | required; must be 3–60 |

### Success — `201`

```json
{
  "ok": true,
  "loan_id": 7,
  "emi": 1737.86,
  "rate": 14.5,
  "total": 10427.16,
  "due_date": "2027-06-06",
  "_debug": "applied at 2026-12-06T23:23:28+05:30"
}
```

Rate is tiered by amount: ≤25k → 14.5%, ≤100k → 18.0%, >100k → 21.5%.

### Errors — mixed shapes

```json
{"ok": false, "error": "name is required"}        // json_die → 400
{"ok": false, "error": "bad phone"}               // json_out → 422
{"status": "error", "msg": "amount and months required"}  // → 400
{"ok": false, "error": "db error: <PDO message>"} // → 500, leaks internals
{"ok": false, "err": "tenure must be 3-60 months"}// → 400, yet another key
```

Side effect: first-time PANs trigger `log_pii()` → plaintext line in
`app.log` including client IP.

## `GET /api.php?action=status&id=N`

| Param | Type | Notes |
|-------|------|-------|
| `id` | int | `intval()`'d; `<= 0` rejected; interpolated into SQL anyway |

### Success — `200`

```json
{
  "ok": true,
  "loan": { "id": "3", "principal": "150000.0", "rate": "21.5",
            "tenure_months": "36", "emi": "5452.44", "outstanding": "112500.0",
            "status": "active", "due_date": "2022-08-03",
            "name": "Mohammed Irfan", "phone": "9812345678", "pan": "ZZZZZ9999Z" },
  "days_late": 1586,
  "late_fee": 27540.39,
  "emi": 5452.44,
  "outstanding": 112500
}
```

Returns **full customer PII** (name, phone, PAN) for any sequential ID.

### Errors

- `400 {"error": "bad id"}` / `{"ok":false,"error":"id required"}` → 400
- `404 {"ok":false,"error":"loan not found"}`
- `500 {"ok":false,"error":"<PDO message>"}`

## `POST /api.php?action=pay`

JSON body: `{"loan_id": int, "amount": number}`.

Runs `UPDATE loans SET outstanding = outstanding - $amt` and auto-closes the
loan when outstanding ≤ 0. **No auth, no CSRF, no `payments` row written.**
Negative `amount` increases `outstanding`; oversized `amount` force-closes any
loan.

### Responses

- Success: `200 {"ok": true, "loan_id": N}`
- Bad input: `400 {"ok":false,"error":"loan_id and amount required"}`
- Failure: `200 {"fatal": "something went wrong"}` — note: HTTP 200 on error

## Unknown action

`404 {"ok": false, "error": "unknown action: <action>"}`

## Caller notes

- `index.php` does **not** call `api.php` — the apply form on the dashboard is
  decorative; it documents the payload format only.
- The "field agent app" referenced in comments is the presumed `pay`/`status`
  consumer, but nothing in the repo implements it.
