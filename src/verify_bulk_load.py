"""Isolated bulk-load integration checks. Run: python -m src.verify_bulk_load --run 1."""
import argparse
from datetime import date
from decimal import Decimal
from getpass import getpass

import psycopg
from psycopg import sql
from psycopg.errors import CheckViolation

from src.audit_data import audit_tables, audit_branch_indicators
from src.benchmark import ROOT
from src.generate_data import (
    TABLES, _check_trigger_state, generate, load, validate_bulk,
)


def fixture():
    d = date(2026, 1, 1)
    return (
        (("TEST", "Test branch", "Bauru", "SP"),),
        ((0, "PF", d), (0, "PF", d)),
        ((0, 0, 0, Decimal("1000"), Decimal("0"), 2, "SAC", d),),
        ((0, 1, date(2026, 2, 1), Decimal("500"), Decimal("0")),
         (0, 2, date(2026, 3, 1), Decimal("500"), Decimal("0"))),
        ((0, date(2026, 2, 1), ((0, Decimal("400")),)),),
    )


def changed(data, table, rows):
    return data[:table] + (rows,) + data[table + 1:]


def assert_empty(conn):
    for table in TABLES:
        if conn.execute(f"SELECT EXISTS (SELECT 1 FROM public.{table})").fetchone()[0]:
            raise AssertionError(f"Partial load survived: {table}")
    _check_trigger_state(conn)


def reject(conn, label, data, prefix=None, *, constraint_name=None):
    if (prefix is None) == (constraint_name is None):
        raise ValueError("Specify exactly one expected error identifier")
    # Catch outside the loader's internal savepoint, then check within
    # the same outer transaction that no rows or trigger changes survived.
    with conn.transaction():
        try:
            load(conn, data)
        except CheckViolation as exc:
            if constraint_name is not None:
                # Native PostgreSQL error messages depend on lc_messages.
                # The structured constraint identifier does not.
                if exc.diag.constraint_name != constraint_name:
                    raise
            elif not exc.diag.message_primary.startswith(prefix):
                raise
        else:
            raise AssertionError(f"Accepted invalid dataset: {label}")
        assert_empty(conn)
    print(f"PASS - {label}; no rows persisted; triggers restored")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.run <= 999:
        parser.error("--run must be between 1 and 999")
    database = f"cooperative_credit_bulk_test_{args.run}"
    config = dict(
        host=input("PostgreSQL host [localhost]: ").strip() or "localhost",
        port=input("Port [5432]: ").strip() or "5432",
        user=input("User [postgres]: ").strip() or "postgres",
        password=getpass("PostgreSQL password: "), connect_timeout=5,
    )
    with psycopg.connect(**config, dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    with psycopg.connect(**config, dbname=database, autocommit=True) as conn:
        for path in sorted((ROOT / "sql").glob("[0-9][0-9]_*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))
        base = fixture()
        loans, installments, payments = base[2:]
        reject(conn, "incomplete schedule", changed(base, 3, installments[:1]),
               "Invalid schedule for loan")
        bad_principal = (loans[0][:3] + (Decimal("1100"),) + loans[0][4:],)
        reject(conn, "principal mismatch", changed(base, 2, bad_principal),
               "Invalid schedule for loan")
        wrong_number = (installments[0], installments[1][:1] + (3,) + installments[1][2:])
        reject(conn, "invalid installment numbering", changed(base, 3, wrong_number),
               "Invalid schedule for loan")
        due = (installments[0][:2] + (date(2025, 12, 31),) + installments[0][3:], installments[1])
        reject(conn, "invalid due date", changed(base, 3, due), "Due date before contract")
        reject(conn, "wrong borrower", changed(base, 4, ((1, *payments[0][1:]),)),
               "Payment ")
        reject(conn, "payment before contract",
               changed(base, 4, ((0, date(2025, 12, 31), payments[0][2]),)), "Payment ")
        reject(conn, "overpayment",
               changed(base, 4, ((0, payments[0][1], ((0, Decimal("501")),)),)),
               "Overpayment of installment")
        # Native CHECK must still run during COPY.
        reject(conn, "native CHECK",
               changed(base, 3, (installments[0][:3] + (Decimal("-500"), Decimal("0")),
                                 installments[1])),
               constraint_name="installments_principal_amount_check")

        # Successful load after several sequence advances/rollbacks.
        dataset = generate(42, 100)
        load(conn, dataset)
        _check_trigger_state(conn)
        audit_tables(conn, dataset)
        audit_branch_indicators(conn, dataset)
        try:
            load(conn, dataset)
        except RuntimeError as exc:
            if "Database must be empty" not in str(exc):
                raise
        else:
            raise AssertionError("Reload into nonempty database accepted")
        print("PASS - nonempty database protected")

        # The loader derives payment amount from allocations. Exercise the
        # independent set-based mismatch check using a deferred UPDATE.
        try:
            with conn.transaction():
                conn.execute("""
                    UPDATE public.payments SET amount = amount + 1
                    WHERE payment_id = (SELECT min(payment_id) FROM public.payments)
                """)
                validate_bulk(conn)
                raise AssertionError("Bulk validator accepted mismatched payment")
        except CheckViolation as exc:
            if not str(exc).startswith("Allocation total differs from payment"):
                raise
        print("PASS - independent bulk payment-total check")
        # Run the existing operational integrity tests with triggers re-enabled.
        conn.execute((ROOT / "tests" / "01_integrity.sql").read_text(encoding="utf-8"))
        _check_trigger_state(conn)
        audit_tables(conn, dataset)
        print(f"SUCCESS - bulk integration checks; database: {database}")
        print(f"Next: python tests/02_concurrency.py --database {database}")


if __name__ == "__main__":
    main()
