"""Integration regression on a new isolated database, never the main database."""
import argparse
from decimal import Decimal
from getpass import getpass

import psycopg
from psycopg import sql
from psycopg.errors import CheckViolation

from src.audit_data import audit_tables, audit_branch_indicators
from src.benchmark import ROOT
from src.generate_data import generate, _check_trigger_state
from src.stream_load import iter_batches, _load_batches, load_stream, audit_stream
from src.verify_bulk_load import assert_empty


def invalid_tail(native=False):
    batches = iter_batches(42, 100, 50)
    yield next(batches)
    m, l, i, p = next(batches)
    if native:
        i = (i[0][:3] + (Decimal("-1"), i[0][4]), *i[1:])
    else:
        l = (l[0][:3] + (l[0][3] + Decimal("1"),) + l[0][4:], *l[1:])
    yield m, l, i, p


def interrupted():
    yield next(iter_batches(42, 100, 50))
    raise RuntimeError("injected generation failure")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=int, default=1)
    args = parser.parse_args()
    if not 1 <= args.run <= 999:
        parser.error("run must be 1..999")
    database = f"cooperative_credit_stream_test_{args.run}"
    config = dict(host=input("PostgreSQL host [localhost]: ").strip() or "localhost",
                  port=input("Port [5432]: ").strip() or "5432",
                  user=input("User [postgres]: ").strip() or "postgres",
                  password=getpass("PostgreSQL password: "), connect_timeout=5)
    with psycopg.connect(**config, dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    with psycopg.connect(**config, dbname=database, autocommit=True) as conn:
        for path in sorted((ROOT / "sql").glob("[0-9][0-9]_*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))
        for native in (False, True):
            with conn.transaction():
                try:
                    _load_batches(conn, invalid_tail(native))
                except CheckViolation as exc:
                    if native:
                        if exc.diag.constraint_name != "installments_principal_amount_check":
                            raise
                    elif not exc.diag.message_primary.startswith("Invalid schedule for loan"):
                        raise
                else:
                    raise AssertionError("Invalid final batch accepted")
                assert_empty(conn)
            print(f"PASS - invalid final batch rollback (native={native})")
        with conn.transaction():
            try:
                _load_batches(conn, interrupted())
            except RuntimeError as exc:
                if str(exc) != "injected generation failure":
                    raise
            else:
                raise AssertionError("Interrupted generator accepted")
            assert_empty(conn)
        print("PASS - generation interruption rolls back previous batches")
        counts = load_stream(conn, 42, 100, 17)
        _check_trigger_state(conn)
        dataset = generate(42, 100)
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            audit_tables(conn, dataset)
            audit_branch_indicators(conn, dataset)
            # Different audit batch size confirms independence from load boundary.
            if audit_stream(conn, 42, 100, 23, indicators=True) != counts:
                raise AssertionError("Wrong counts")
        try:
            load_stream(conn, 42, 100, 17)
        except RuntimeError as exc:
            if "Database must be empty" not in str(exc):
                raise
        else:
            raise AssertionError("Nonempty database accepted")
        print("PASS - nonempty database protected")
        # Existing SQL regressions have their own BEGIN/ROLLBACK fixtures.
        for path in sorted((ROOT / "tests").glob("[0-9][0-9]_*.sql")):
            conn.execute(path.read_text(encoding="utf-8"))
            print(f"PASS - {path.name}")
        _check_trigger_state(conn)
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            audit_stream(conn, 42, 100, 31, indicators=True)
        print(f"SUCCESS - stream integration; database: {database}")
        print(f"Next: python tests/02_concurrency.py --database {database}")


if __name__ == "__main__":
    main()
