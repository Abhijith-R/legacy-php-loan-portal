-- seed.sql - populate loans.db with sample data
-- usage: sqlite3 loans.db < seed.sql
-- or:     php -r "new PDO('sqlite:loans.db')->exec(file_get_contents('seed.sql'));"

DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS loans;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL,
    pan         TEXT NOT NULL,
    created_on  TEXT NOT NULL DEFAULT (date('now'))
);

CREATE TABLE loans (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id     INTEGER NOT NULL REFERENCES customers(id),
    principal       REAL NOT NULL,
    rate            REAL NOT NULL,
    tenure_months   INTEGER NOT NULL,
    emi             REAL NOT NULL,
    outstanding     REAL NOT NULL,
    status          TEXT NOT NULL DEFAULT 'active',   -- active | closed | defaulted
    due_date        TEXT,
    closed_on       TEXT,
    created_on      TEXT NOT NULL DEFAULT (date('now'))
);

CREATE TABLE payments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    loan_id     INTEGER NOT NULL REFERENCES loans(id),
    amount      REAL NOT NULL,
    paid_on     TEXT NOT NULL DEFAULT (date('now')),
    note        TEXT
);

-- 5 customers, a mix of good and "interesting" borrowers
INSERT INTO customers (name, phone, pan, created_on) VALUES
('Ramesh Kumar',   '9845012345', 'ABCDE1234F', '2019-06-11'),
('Sunita Devi',    '9008123456', 'PQRSX5678K', '2020-01-22'),
('Mohammed Irfan', '9812345678', 'ZZZZZ9999Z', '2020-08-03'),
('Lakshmi Narayan','9887766554', 'MNOPQ2345L', '2021-02-17'),
('Vikram Singh',   '9722001122', 'TUVWX6789M', '2021-11-30');

-- 5 loans covering different tiers / states
INSERT INTO loans (customer_id, principal, rate, tenure_months, emi, outstanding, status, due_date, closed_on, created_on) VALUES
-- paid-off old loan
(1, 25000, 14.5, 12, 2241.75, 0.00, 'closed', '2020-06-15', '2020-05-28', '2019-06-15'),
-- active, on track
(2, 80000, 18.0, 24, 3991.19, 64000.00, 'active', '2023-01-22', NULL, '2021-01-22'),
-- active, overdue -> shows late fee on index
(3, 150000, 21.5, 36, 5452.44, 112500.00, 'active', '2022-08-03', NULL, '2019-08-03'),
-- active recent
(4, 50000, 18.0, 18, 3189.04, 41500.00, 'active', '2022-08-17', NULL, '2020-08-17'),
-- defaulted
(5, 200000, 21.5, 48, 6543.12, 200000.00, 'defaulted', '2021-11-30', NULL, '2018-11-30');

INSERT INTO payments (loan_id, amount, paid_on, note) VALUES
(1, 2241.75, '2020-05-28', 'final'),
(2, 3991.19, '2022-12-22', 'emi'),
(2, 3991.19, '2023-01-22', 'emi'),
(4, 3189.04, '2022-07-17', 'emi'),
(4, 3189.04, '2022-08-17', 'emi');
