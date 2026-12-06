# Architecture

## System context

QuickLoan Express is a single-process PHP application served by the PHP built-in
web server (`php -S localhost:8000`). There is exactly one runtime artifact — a
SQLite file — and two plaintext log files. No external services, no queue, no
cache, no session storage beyond a client-side cookie.

```mermaid
flowchart TB
    subgraph Client
        Browser["Staff browser"]
        FieldApp["Field agent app<br/>(undocumented caller of api.php)"]
    end

    subgraph Host["Single host — php -S docroot"]
        Index["index.php<br/>Dashboard + loan table + ad-hoc GET actions"]
        Api["api.php<br/>JSON API: apply / status / pay"]
        Config["config.php<br/>DB handle, globals, log_pii(), log_err()"]

        subgraph Storage
            DB[("loans.db<br/>SQLite, docroot-relative path")]
            AppLog["app.log<br/>plaintext PII audit trail"]
            ErrLog["errors.log"]
        end
    end

    Browser -->|page views, ?q= search,<br/>?action=mark_paid, ?login=admin| Index
    FieldApp -->|POST apply, GET status, POST pay| Api
    Index --> Config
    Api --> Config
    Config --> DB
    Config -->|log_pii on new customer| AppLog
    Config -->|log_err on failures| ErrLog
```

## Components

### `config.php` — the junk drawer
- Opens `sqlite:loans.db` via PDO (`ERRMODE_EXCEPTION`), enables foreign keys.
- Defines globals: `$app_name`, `$admin_user`/`$admin_pass`, `$min_loan_amt`,
  `$max_loan_amt`, `$reminder_days`.
- `log_pii($name, $phone, $pan)` — appends a plaintext line (name, phone, PAN,
  IP, timestamp) to `app.log`. Called only from `api.php?action=apply` when a
  *new* customer is created.
- `log_err($msg)` — appends to `errors.log`.
- Sets `display_errors=1` — PHP warnings/notices render into HTTP responses.

### `index.php` — the monolith (~190 lines)
Everything the dashboard needs lives here:
1. **Pseudo-auth**: `?login=admin` sets cookie `ql_session=yes_please`;
   `$logged_in` gates the "mark paid" link only (cosmetic, not security).
2. **GET action**: `?action=mark_paid&loan_id=N` runs an interpolated
   `UPDATE loans SET status='closed'` — no CSRF token.
3. **Search**: `?q=` builds a `LIKE`/`id` query by string interpolation.
4. **Aggregates**: active count + outstanding sum for the tiles.
5. **Business logic**: `calc_emi()` (dead code — EMI comes from the DB) and
   `calc_late_fee()` (Rs. 50/week vs 2%/month-equivalent, whichever is larger).
6. **HTML**: table renders loans joined to customers; per-row late fee computed
   in PHP at render time.

### `api.php` — procedural JSON endpoints
- `?action=apply` (POST): JSON or form body → validate with `isset` → upsert
  customer by PAN → pick rate tier → compute EMI → insert loan → respond.
- `?action=status&id=N` (GET): interpolated-ID lookup → returns loan + customer
  PII + days-late + late fee.
- `?action=pay` (POST): unauthenticated balance update via interpolated
  `UPDATE ... outstanding = outstanding - $amt`.
- Error handling is deliberately inconsistent: `json_die()`, `json_out()` with
  varying status codes, and one raw `echo json_encode` path.

### `seed.sql`
Schema + 5 customers / 5 loans / 5 payments covering closed, active, overdue,
and defaulted states. Run once via `sqlite3 loans.db < seed.sql`.

## Deployment view

```mermaid
deployment-beta
    node server ["php -S localhost:8000<br/>(docroot = repo dir)"]
    node db ["loans.db (SQLite file)"]
    node logs ["app.log, errors.log"]

    server --> db
    server --> logs
```

Everything — code, database, and logs — sits in the same directory. Any file in
the docroot is served as a static asset, which is why `loans.db` and `app.log`
are downloadable over HTTP (see [Security](security.md)).

## Request lifecycle (page view)

```mermaid
sequenceDiagram
    participant B as Browser
    participant I as index.php
    participant C as config.php
    participant D as loans.db

    B->>I: GET /index.php?q=...&action=...
    I->>C: require (opens PDO, defines globals)
    I->>I: cookie check → $logged_in
    alt action=mark_paid
        I->>D: UPDATE loans ... WHERE id = $lid
    end
    I->>D: SELECT loans JOIN customers (search or latest 100)
    I->>D: SELECT COUNT/SUM aggregates
    I->>I: per-row calc_late_fee()
    I-->>B: HTML page (mixed PHP/HTML, inline CSS)
```

## Notable absences

- No routing — URLs map directly to `.php` files.
- No models/migrations — schema lives only in `seed.sql`.
- No dependency manager (`composer.json` does not exist).
- No tests, no CI, no environment separation.
- No real authentication, authorization, CSRF protection, or input validation
  library.
