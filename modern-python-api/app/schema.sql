CREATE TABLE IF NOT EXISTS customers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL,
    pan         TEXT NOT NULL,
    created_on  TEXT NOT NULL DEFAULT (date('now'))
);

CREATE TABLE IF NOT EXISTS loans (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id     INTEGER NOT NULL REFERENCES customers(id),
    principal       REAL NOT NULL,
    rate            REAL NOT NULL,
    tenure_months   INTEGER NOT NULL,
    emi             REAL NOT NULL,
    outstanding     REAL NOT NULL,
    status          TEXT NOT NULL DEFAULT 'active',
    due_date        TEXT,
    closed_on       TEXT,
    created_on      TEXT NOT NULL DEFAULT (date('now'))
);

CREATE TABLE IF NOT EXISTS payments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    loan_id     INTEGER NOT NULL REFERENCES loans(id),
    amount      REAL NOT NULL,
    paid_on     TEXT NOT NULL DEFAULT (date('now')),
    note        TEXT
);
