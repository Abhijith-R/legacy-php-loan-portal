# Security Posture

Full findings with verification evidence: [`../SECURITY-AUDIT.md`](../SECURITY-AUDIT.md).
This page is the architectural view — *why* the app is exposed, not just what.

## Trust boundaries (and their absence)

```mermaid
flowchart LR
    Internet["Anyone on the network"] -->|"no auth on api.php"| Api["api.php"]
    Staff["Staff (cookie = 'yes_please')"] --> Index["index.php"]
    Api --> Docroot["docroot = repo dir"]
    Index --> Docroot
    Docroot -.->|"static file serving"| Exposed["loans.db + app.log<br/>downloadable by anyone"]
```

Three structural problems compound:

1. **Docroot contains data.** `config.php` opens `loans.db` via a relative
   path, so the SQLite file — and the PII logs `config.php` writes — sit in the
   same directory the web server serves statically.
2. **No real authn/authz.** Browser "login" is `?login=admin` → a cookie set to
   a literal string. The JSON API has nothing at all; `pay` mutates financial
   state unauthenticated.
3. **PII is a first-class output.** `log_pii()` writes plaintext PANs to a
   web-accessible file, and `status` returns full customer records by
   enumerable integer ID.

## Attack surface map

| Surface | Vector | Impact |
|---------|--------|--------|
| `index.php?q=` | SQL injection (string interpolation) | Full DB read/write via stacked queries depends on PDO driver; confirmed read |
| `index.php?action=mark_paid` | CSRF (GET, no token) | Force-close any loan |
| `index.php?login=admin` | Hardcoded cookie value | Unlock admin UI actions |
| `api.php?action=pay` | No auth + interpolated `UPDATE` | Corrupt balances, force-close loans, negative amounts inflate debt |
| `api.php?action=status` | ID enumeration | Harvest all customer PII |
| `api.php?action=apply` | PII logging side effect | Poison `app.log` (web-readable) |
| `/loans.db`, `/app.log`, `/seed.sql` | Static file exposure | Direct download of DB + PII logs |

## Secrets & sensitive data inventory

- `config.php`: `$admin_pass = "admin123"` (hardcoded, committed)
- `loans.db`: PANs, phones, names — plaintext at rest
- `app.log`: same PII again, plaintext, web-accessible
- `seed.sql`: realistic-format fake PANs (safe, but do not reuse pattern for real data)

## What a modernization must fix (priority order)

1. Move data/logs out of docroot; deny direct access.
2. Parameterize **all** SQL; add a validation layer on inputs.
3. Real authentication + authorization; CSRF tokens on mutations.
4. Remove PII from logs; return minimal fields from APIs.
5. Replace `REAL` money columns with integer minor units.
