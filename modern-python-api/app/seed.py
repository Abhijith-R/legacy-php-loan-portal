"""Seed the database with the same sample data as legacy seed.sql.

Run:  python -m app.seed
"""

from . import db

CUSTOMERS = [
    ("Ramesh Kumar",   "9845012345", "ABCDE1234F", "2019-06-11"),
    ("Sunita Devi",    "9008123456", "PQRSX5678K", "2020-01-22"),
    ("Mohammed Irfan", "9812345678", "ZZZZZ9999Z", "2020-08-03"),
    ("Lakshmi Narayan","9887766554", "MNOPQ2345L", "2021-02-17"),
    ("Vikram Singh",   "9722001122", "TUVWX6789M", "2021-11-30"),
]

LOANS = [
    # (customer_id, principal, rate, tenure, emi, outstanding, status, due, closed, created)
    (1, 25000,  14.5, 12, 2241.75,     0.00, "closed",     "2020-06-15", "2020-05-28", "2019-06-15"),
    (2, 80000,  18.0, 24, 3991.19, 64000.00, "active",     "2023-01-22", None,        "2021-01-22"),
    (3, 150000, 21.5, 36, 5452.44, 112500.00, "active",    "2022-08-03", None,        "2019-08-03"),
    (4, 50000,  18.0, 18, 3189.04, 41500.00, "active",     "2022-08-17", None,        "2020-08-17"),
    (5, 200000, 21.5, 48, 6543.12, 200000.00, "defaulted", "2021-11-30", None,        "2018-11-30"),
]

PAYMENTS = [
    (1, 2241.75, "2020-05-28", "final"),
    (2, 3991.19,  "2022-12-22", "emi"),
    (2, 3991.19,  "2023-01-22", "emi"),
    (4, 3189.04,  "2022-07-17", "emi"),
    (4, 3189.04,  "2022-08-17", "emi"),
]


def seed_db(force: bool = False) -> None:
    db.init_db()
    existing = db.query_one("SELECT COUNT(*) AS n FROM customers")
    if existing and existing["n"] > 0 and not force:
        print("already seeded — pass force=True to reseed")
        return
    conn = db.connect()
    try:
        conn.execute("BEGIN")
        if force:
            conn.execute("DELETE FROM payments")
            conn.execute("DELETE FROM loans")
            conn.execute("DELETE FROM customers")
            conn.execute("DELETE FROM sqlite_sequence")
        for name, phone, pan, created in CUSTOMERS:
            conn.execute(
                "INSERT INTO customers (name, phone, pan, created_on) VALUES (?,?,?,?)",
                (name, phone, pan, created),
            )
        for cid, prin, rate, tenure, emi, out, status, due, closed, created in LOANS:
            conn.execute(
                """INSERT INTO loans
                     (customer_id, principal, rate, tenure_months, emi, outstanding,
                      status, due_date, closed_on, created_on)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (cid, prin, rate, tenure, emi, out, status, due, closed, created),
            )
        for loan_id, amount, paid_on, note in PAYMENTS:
            conn.execute(
                "INSERT INTO payments (loan_id, amount, paid_on, note) VALUES (?,?,?,?)",
                (loan_id, amount, paid_on, note),
            )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print("seeded 5 customers, 5 loans, 5 payments")


if __name__ == "__main__":
    import sys
    seed_db(force="--force" in sys.argv)
