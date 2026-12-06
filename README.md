# QuickLoan Express — Legacy Loan Portal

Internal retail loan & EMI processing portal. Written in **PHP 7.4 + SQLite**,
circa 2015–2021. This is production code. Do not judge it.

## Run it locally

```bash
cd legacy-php-loan-portal

# create the sqlite db and seed it (5 sample loans/customers)
sqlite3 loans.db < seed.sql

# serve it
php -S localhost:8000
```

Then open http://localhost:8000

No composer, no framework, no migrations, no tests. That's the point.

## Documentation

DeepWiki-style docs live in [`docs/`](docs/README.md):
[architecture](docs/architecture.md) · [data & flows](docs/data-and-flows.md) ·
[API reference](docs/api.md) · [security](docs/security.md)

## What's in here

| File        | Purpose                                                        |
|-------------|----------------------------------------------------------------|
| `config.php`| DB path, globals, and a helper that happily logs raw PII       |
| `index.php` | Dashboard + loan table. HTML, SQL, and business logic in one.  |
| `api.php`   | JSON endpoints: `?action=apply`, `?action=status&id=N`, `?action=pay` |
| `seed.sql`  | Schema + sample data                                           |

## Known issues (for the modernization effort)

- SQL built by string interpolation in several places (search box, status/pay endpoints)
- Customer PII (name/phone/PAN) written in plaintext to `app.log` on every application
- "Auth" is a cookie set to the literal string `yes_please`
- `api.php?action=pay` has no authentication at all
- EMI/late-fee logic is duplicated between `index.php` and `api.php` with slightly
  different formulas
- Error responses use three different JSON shapes depending on which code path failed
- Magic numbers everywhere; no config file discipline
- No CSRF protection; `mark_paid` is a GET that mutates state
