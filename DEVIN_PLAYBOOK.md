# Devin Playbook — Legacy PHP → Python Modernization

A repeatable process for converting a brownfield PHP app into a clean Python
service **without changing observable business behavior**. Distilled from the
`legacy-php-loan-portal` → `modern-python-api/` migration in this repo.

**Golden rule:** characterize first, port second, verify parity always. The
code is easy to rewrite; *proving the rewrite is faithful* is the real work.

---

## Phase 0 — Discovery & blueprint

- [ ] Locate or create the spec. If a discovery doc (e.g. `DEEPWIKI_SPEC.md`,
      `docs/`) is missing, generate one from source before touching code:
      file inventory, endpoints, schema, business rules.
- [ ] Run a security audit **first** (`SECURITY-AUDIT.md` style): it doubles as
      the list of behaviors that are *bugs you must preserve* vs. *bugs you may
      fix* — and that distinction must be explicit.
- [ ] Inventory business logic: formulas, magic numbers, rate tables, date
      math, rounding, state machines. Grep for duplicated logic — legacy apps
      often have 2+ divergent implementations of the same rule.
- [ ] Map the HTTP contract: every endpoint, method, param, success payload,
      and — critically — **every distinct error shape**.

## Phase 1 — Stand up the legacy app

Goal: a *running* legacy instance you can interrogate for golden values.

- [ ] Check the toolchain: `php -v`, `composer`, DB CLI (`sqlite3`, `mysql`).
      On macOS arm64, PHP 7.4 binaries may not exist — a static PHP CLI build
      (e.g. `dl.static-php.dev`) works; you may need `-d pcre.jit=0`.
- [ ] If no PHP/Docker/Homebrew exists, download a static binary to `/tmp` —
      don't fight the package manager.
- [ ] Seed the DB (`seed.sql` or equivalent) and boot `php -S localhost:8000`.
- [ ] Smoke-test every endpoint; confirm the DB file and log files exist.

## Phase 2 — Capture golden values (before writing any Python)

Write down *observed* outputs, not derived ones:

- [ ] For each calculation (EMI, fees, taxes): hit the live endpoint across a
      matrix — boundary values (min/max/tier edges), term lengths, zero/edge
      inputs. Record exact JSON responses.
- [ ] For each endpoint: success response, 404 case, each validation failure,
      malformed input, unexpected method/content-type.
- [ ] For state mutations: capture before/after DB state (outstanding
      balances, status transitions, side-effect rows).
- [ ] For logging/PII: capture exactly what lands in log files.
- [ ] Note anything date-dependent (`days_late`, `due_date`) — goldens for
      those must be computed dynamically in tests.

## Phase 3 — Scaffold the Python service

Recommended layout (see `modern-python-api/`):

```
modern-python-api/
  app/
    main.py            # FastAPI app factory, lifespan → init_db
    config.py          # env-overridable paths + business constants
    db.py              # sqlite3 connection, init_db, parameterized helpers
    schema.sql         # DDL identical to legacy schema
    models.py          # Pydantic v2 request/response schemas
    routers/           # one module per resource
    services/          # pure business logic (math, fees, audit)
    seed.py            # same sample data as legacy seed.sql
  tests/
    conftest.py                  # fresh temp DB + TestClient per test
    test_business_logic.py       # pure-function goldens
    test_characterization.py     # API-level goldens
    test_legacy_parity.py        # opt-in live comparison vs PHP
  requirements.txt, README.md, .gitignore
```

Non-negotiables:

- [ ] **Parameterized queries only** — grep the final code for f-string/`%`/`+`
      SQL interpolation; there should be zero hits.
- [ ] **Pydantic v2 validation** at the schema layer; pick HTTP status codes
      deliberately (422 for validation).
- [ ] **PII redaction** in logs — mask name/phone/ID numbers; unit-test that
      raw values never appear in the log file.
- [ ] Lazy env-based config (`LOAN_API_DB`, `LOAN_API_LOG_DIR`) so tests get a
      fresh DB per test without re-importing.
- [ ] `.gitignore` for `*.db`, `logs/`, `__pycache__/` **before** the first
      commit — legacy docroots leak DBs and PII logs over HTTP.

## Phase 4 — Port the math faithfully

The subtle part. Watch for:

- [ ] **Rounding**: PHP `round()` = half away from zero on the *binary double*.
      Python `round()` = banker's rounding. Reproduce PHP with
      `Decimal(repr(x)).quantize(Decimal("0.01"), ROUND_HALF_UP)` — but
      **verify against the PHP binary** on `.xx5` edge cases; `repr()` can
      diverge from PHP's internal pre-rounding.
- [ ] **Date arithmetic**: `strtotime('+N months')` *overflows* (Jan 31 → Mar 3).
      Decide: replicate the quirk or clamp — either way, document it as a
      deviation and exclude it from strict parity assertions.
- [ ] **Order-of-operations quirks**: side effects before validation, dedup
      checks by unusual keys (e.g. PAN), integer coercion (`intval`) that
      silently turns garbage into 0.
- [ ] **Duplicate logic**: if the legacy app computes the same thing two ways
      (e.g. `index.php` vs `api.php` late-fee), pick one canonical formula,
      verify it reproduces *both* observed outputs, and document the choice.
- [ ] **Float money**: keep `REAL`/float for parity; note integer-minor-units
      as modernization follow-up, don't silently change stored precision.

## Phase 5 — Tests (write them BEFORE the implementation passes)

- [ ] `test_business_logic.py` — pure functions against golden tables
      (parametrized: amount × months → exact emi/rate/total).
- [ ] `test_characterization.py` — API tests asserting exact business values,
      status codes, DB side effects (rows written, balances updated), and
      redaction (raw PII absent from logs).
- [ ] `test_legacy_parity.py` — opt-in suite gated on `LEGACY_BASE_URL`:
      fire identical payloads at both servers, assert business fields match.
      Run it while the PHP server is still up — it's the strongest evidence
      the port is faithful.
- [ ] Run the suite; expect failures first, then implement until green.

## Phase 6 — Verify & ship

- [ ] `pytest` green: characterization + parity (with `LEGACY_BASE_URL` set).
- [ ] Boot `uvicorn` for real; curl `/health`, a seeded `GET`, and a `POST`;
      inspect the audit log output manually.
- [ ] README for the new service: run steps, endpoint mapping table
      (legacy `?action=` → REST paths), and an **intentional deviations**
      section — every place you chose correctness over fidelity, listed.
- [ ] Git: feature branch → PR → merge (match repo convention). Never commit
      `*.db`, `*.log`, or runtime artifacts.

## Known pitfalls checklist

| Pitfall | Symptom | Fix |
|---------|---------|-----|
| PHP round vs Python round | EMI off by a cent on `.xx5` | `Decimal(repr())` + `ROUND_HALF_UP`; verify vs PHP |
| `strtotime` month overflow | due_date differs on month-ends | clamp + document deviation |
| Seeded-data collisions | test "new customer" path never fires | use PANs/keys not present in seed |
| Cached logger/DB path | tests write to wrong log dir | reset singletons; read env lazily |
| Python 3.9 constraints | newest FastAPI/pydantic won't install | let pip resolve; pin after install |
| Static PHP binary JIT | `preg_replace` warnings | `php -d pcre.jit=0 -S ...` |
| Docroot data exposure | `/loans.db` downloadable | keep data outside docroot in the port |
| Error-shape mismatch | parity tests fail on envelopes | compare *business fields*, not error JSON |
| Missing spec file | no blueprint to work from | generate docs from source first (Phase 0) |

## Definition of done

- [ ] All characterization tests pass against the new service
- [ ] Live parity suite passes against the running legacy app (when available)
- [ ] Zero interpolated SQL; Pydantic validation on all inputs
- [ ] No raw PII in any log or error response
- [ ] Deviations documented; security follow-ups tracked, not silently fixed
