# Security Audit — QuickLoan Express (legacy PHP portal)

Audit date: 2026-12-06. Scope: `config.php`, `index.php`, `api.php`, `seed.sql`.
Method: manual code review + live verification against `php -S localhost:8000`.

> This document exists to benchmark the modernization effort. Every finding below
> is intentionally present in the code — do not "fix" it on this branch.

## Critical

### C1. SQLite database file is world-readable over HTTP
`config.php` uses a relative path `loans.db`, which `php -S` serves as a static
file from the docroot.

Verified: `GET /loans.db` → `200`, full database (customers, loans, payments,
all PII) downloadable.

### C2. PII log file is world-readable over HTTP
`log_pii()` in `config.php` appends plaintext name/phone/PAN to `app.log` in the
docroot. `GET /app.log` → `200`.

### C3. SQL injection in loan search
`index.php` builds the search query by string interpolation:

```php
$rows = $db->query("... WHERE c.name LIKE '%$search%' OR l.id = '$search'");
```

Verified: `GET /index.php?q=test'OR'1'='1` returns all loan rows.

## High

### H1. Broken authentication
- `index.php?login=admin` sets cookie `ql_session=yes_please` — a guessable
  literal string. No password is ever checked.
- `api.php` has **no authentication at all** on any endpoint.

### H2. Unauthenticated state-changing endpoint
`api.php?action=pay` lets anyone POST a payment against any `loan_id`.
`amount` is attacker-controlled; negative or oversized values corrupt
`outstanding` and can force-close loans. No CSRF token, no auth.

### H3. CSRF on admin action
`index.php?action=mark_paid&loan_id=N` mutates state via GET with no token.

## Medium

### M1. Full PII returned by status API
`api.php?action=status&id=N` returns name, phone, and PAN for any loan with no
auth — enumerable by integer ID.

### M2. Verbose error disclosure
`display_errors=1` in `config.php`, and API error paths return raw
`$e->getMessage()` (e.g. `"db error: ..."`) to clients.

### M3. Hardcoded credentials
`$admin_user = "admin"`, `$admin_pass = "admin123"` in `config.php`.

### M4. Plaintext PII at rest
PAN (a government ID) stored unhashed/unencrypted in SQLite; `app.log` keeps a
second plaintext copy.

### M5. Money as `REAL`
All amounts use floating point — rounding drift guaranteed at scale.

## Low

- `htmlspecialchars()` used without `ENT_QUOTES` (attribute-context escaping gap)
- No security headers (CSP, X-Frame-Options, etc.)
- No rate limiting on any endpoint
- `seed.sql` PANs are realistic-format fake IDs — fine for demo, do not reuse

## Notes for modernization

- Prepared statements everywhere; parameterized search.
- Move `loans.db`, `app.log`, `errors.log` outside the docroot (or deny via server config).
- Real authn/authz (session + password hash at minimum); CSRF tokens on mutations.
- Stop logging PII; hash/truncate identifiers in audit logs.
- Schema migration to DECIMAL/integer minor units for money.
