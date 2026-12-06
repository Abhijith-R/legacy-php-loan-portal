# Data Model & Flows

## Entity-relationship diagram

```mermaid
erDiagram
    customers ||--o{ loans : "takes out"
    loans ||--o{ payments : "receives"

    customers {
        int id PK
        text name
        text phone
        text pan "government ID, stored plaintext"
        text created_on
    }

    loans {
        int id PK
        int customer_id FK
        real principal
        real rate "annual %, tiered 14.5/18/21.5"
        int tenure_months
        real emi "snapshot at origination"
        real outstanding "mutated by payments"
        text status "active | closed | defaulted"
        text due_date
        text closed_on
        text created_on
    }

    payments {
        int id PK
        int loan_id FK
        real amount
        text paid_on
        text note
    }
```

Schema source: `seed.sql`. Foreign keys are enforced via
`PRAGMA foreign_keys = ON` in `config.php`. Note: `payments` is written by
nobody — `api.php?action=pay` updates `loans.outstanding` directly and never
inserts a `payments` row.

## Rate tiers & EMI calculation

Interest rate is chosen by principal only (CIBIL integration "coming soon" since
2018):

```mermaid
flowchart LR
    A["amount <= 25,000"] --> R1["14.5%"]
    B["25,000 < amount <= 100,000"] --> R2["18.0%"]
    C["amount > 100,000"] --> R3["21.5%"]
```

EMI uses the reducing-balance formula (copied from StackOverflow, per code
comment):

```
m = rate / 100 / 12
emi = principal * m / (1 - (1 + m)^-months)
```

The result is **snapshotted** into `loans.emi` at apply time. `index.php`
recomputes nothing for display — it reads the stored value.

## Late fee logic (duplicated, slightly different)

Two implementations exist:

| Location | Formula |
|----------|---------|
| `index.php::calc_late_fee()` | `max(ceil(days/7)*50, monthly_equiv)` where `monthly_equiv = round(out*0.02/4.33,2) * ceil(days/30.4)` |
| `api.php` status action | `max(ceil(days/7)*50, round(out*0.02/4.33,2) * ceil(days/30.4))` — same idea, marginally different rounding order |

Business rule (from a 2016 phone call, no documentation): **Rs. 50 flat per
week overdue, or 2% of outstanding per month-equivalent — whichever is larger.**
Late fees are computed at read time; they are never persisted.

## Sequence: loan application (`api.php?action=apply`)

```mermaid
sequenceDiagram
    participant C as Client
    participant A as api.php
    participant G as globals ($min/$max_loan_amt)
    participant L as log_pii()
    participant D as loans.db

    C->>A: POST ?action=apply (JSON or form body)
    A->>A: isset() checks (name, phone>=10, pan, amount, months)
    A->>A: normalize phone (strip non-digits), PAN (upper, len==10)
    A->>D. customers: SELECT id WHERE pan=?
    alt new customer
        A->>L: log_pii(name, phone, pan) → app.log
        A->>D: BEGIN; INSERT customer; COMMIT
    end
    A->>G: bounds check amount
    A->>A: pick rate tier, compute EMI, due_date = +months
    A->>D: INSERT loan (status='active')
    A-->>C: 201 {ok, loan_id, emi, rate, total, due_date, _debug}
```

Inconsistent bits worth noting: `json_die()` (400) vs `json_out(...,422/400)`
vs leaked `"db error: <PDO message>"` (500); success includes a `_debug` field;
form-encoded bodies are silently accepted alongside JSON.

## Sequence: status check (`api.php?action=status&id=N`)

```mermaid
sequenceDiagram
    participant C as Client
    participant A as api.php
    participant D as loans.db

    C->>A: GET ?action=status&id=N
    A->>A: intval(id); reject id<=0
    A->>D: SELECT loan JOIN customer WHERE l.id = $id
    Note over A,D: interpolated SQL — id is intval'd,<br/>but still not parameterized
    alt not found
        A-->>C: 404 {ok:false, error:'loan not found'}
    else found
        A->>A: days_late = today - due_date; late fee recompute
        A-->>C: 200 {ok, loan+PII, days_late, late_fee, emi, outstanding}
    end
```

No authentication — IDs are sequential integers, so the whole loan book is
enumerable.

## Sequence: payment (`api.php?action=pay`)

```mermaid
sequenceDiagram
    participant C as Client
    participant A as api.php
    participant D as loans.db

    C->>A: POST ?action=pay {loan_id, amount}
    Note over C,A: NO AUTH — anyone can call this
    A->>D: UPDATE loans SET outstanding = outstanding - $amt,<br/>status='closed' when <=0
    Note over A,D: interpolated SQL; no payments row is written;<br/>negative amt inflates outstanding
    A-->>C: 200 {ok:true, loan_id}
```

## Data flow summary

```mermaid
flowchart LR
    subgraph Ingest
        Apply["apply action"] -->|INSERT| Cust[("customers")]
        Apply -->|INSERT| Loans[("loans")]
    end
    subgraph Mutate
        Pay["pay action"] -->|UPDATE outstanding| Loans
        Paid["index mark_paid (GET)"] -->|UPDATE status='closed'| Loans
    end
    subgraph Read
        Loans -->|JOIN| Index["index.php table + tiles"]
        Loans -->|JOIN| Status["status action JSON"]
        Loans -->|aggregate| Tiles["active count / outstanding sum"]
    end
    subgraph SideEffects
        Apply -.->|new PAN only| PII["app.log (plaintext PII)"]
        All["any exception"] -.-> Err["errors.log"]
    end
```

Key data-flow facts:

- **PII flows to disk**: name/phone/PAN → `app.log` (plaintext) on every *new*
  customer application, plus IP address.
- **PII flows to clients**: `status` endpoint returns full customer record.
- **`outstanding` is the only mutable balance** — derived state like "amount
  paid" must be inferred (`principal - outstanding`), and `payments` is
  vestigial.
- **Status transitions**: `active → closed` (via `mark_paid` or `pay` when
  outstanding ≤ 0); `defaulted` is set only by seed data — nothing in the app
  ever writes it.
