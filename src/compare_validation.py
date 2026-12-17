"""PERF-03: equivalence fixtures and paired read-only validation benchmark.

Run from the repository root:
    python -m src.compare_validation --run 1
Uses a NEW small fixture database and an existing 10,000-member stream profile.
Select the profile with --profile-database; the default uses the current naming convention.
No existing database is modified. The original bulk loader keeps the reference SQL.
"""
import argparse
import json
from getpass import getpass
from statistics import median
from time import perf_counter

import psycopg
from psycopg import sql
from psycopg.errors import CheckViolation

from src.audit_data import audit_tables
from src.benchmark import ROOT
from src.generate_data import TABLES, VALIDATION_SQL, _check_trigger_state, load
from src.profile_diagnostics import CHECK_NAMES, validation_plans
from src.verify_bulk_load import fixture

from src.validation_variants import COMBINED_SQL, COMBINED_NAMES


class RollbackFixture(Exception):
    pass


def scripts():
    return {
        "reference": VALIDATION_SQL.read_text(encoding="utf-8"),
        "combined": COMBINED_SQL.read_text(encoding="utf-8"),
    }


def outcome(conn, statement):
    # Savepoint: failed validator does not destroy the surrounding fixture.
    try:
        with conn.transaction():
            conn.execute(statement)
    except CheckViolation as exc:
        return {"accepted": False, "sqlstate": exc.sqlstate,
                "message": exc.diag.message_primary}
    return {"accepted": True}


def compare_outcomes(conn, validators, name, expected, prefixes):
    outcomes = {key: outcome(conn, statement)
                for key, statement in validators.items()}
    for key, result in outcomes.items():
        if result["accepted"] != expected:
            raise AssertionError(f"{name}: {key} unexpected outcome {result}")
        if not expected and (result["sqlstate"] != "23514"
                             or not result["message"].startswith(prefixes[key])):
            raise AssertionError(f"{name}: {key} unexpected rejection {result}")
    print(f"PASS - {name}; both {'accept' if expected else 'reject'}", flush=True)
    return outcomes


def verify(config, database, validators):
    with psycopg.connect(**config, dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    with psycopg.connect(**config, dbname=database, autocommit=True) as conn:
        for name in ("01_schema.sql", "02_integrity.sql"):
            conn.execute((ROOT / "sql" / name).read_text(encoding="utf-8"))
        results = {"empty": compare_outcomes(conn, validators, "empty portfolio", True, {})}
        base = fixture()
        load(conn, base)
        schedule = "Invalid schedule for loan"
        combined = "Invalid schedule or due date for loan"
        def same(prefix):
            return {"reference": prefix, "combined": prefix}

        schedule_error = {"reference": schedule, "combined": combined}
        date_error = {"reference": "Due date before contract for loan", "combined": combined}
        cases = [
            ("valid", (), True, {}),
            ("due_equal_contract", (
                "UPDATE public.installments SET due_date=DATE '2026-01-01' WHERE installment_number=1",
            ), True, {}),
            ("due_before_contract", (
                "UPDATE public.installments SET due_date=DATE '2025-12-31' WHERE installment_number=2",
            ), False, date_error),
            ("invalid_due_not_first_number", (
                "UPDATE public.installments SET due_date=DATE '2025-01-01' WHERE installment_number=2",
                "UPDATE public.installments SET due_date=DATE '2026-02-01' WHERE installment_number=1",
            ), False, date_error),
            ("missing_installment", (
                "DELETE FROM public.installments WHERE installment_number=2",
            ), False, schedule_error),
            ("empty_schedule", (
                "DELETE FROM public.payment_allocations",
                "DELETE FROM public.payments",
                "DELETE FROM public.installments",
            ), False, schedule_error),
            ("principal_mismatch", (
                "UPDATE public.loans SET principal_amount=principal_amount+1",
            ), False, schedule_error),
            ("invalid_numbering", (
                "UPDATE public.installments SET installment_number=3 WHERE installment_number=2",
            ), False, schedule_error),
            ("mixed_schedule_due", (
                "UPDATE public.loans SET principal_amount=principal_amount+1",
                "UPDATE public.installments SET due_date=DATE '2025-12-31' WHERE installment_number=2",
            ), False, schedule_error),
            ("wrong_payment_total", (
                "UPDATE public.payments SET amount=amount+1",
            ), False, same("Allocation total differs from payment")),
            ("overpayment", (
                "UPDATE public.payments SET amount=501",
                "UPDATE public.payment_allocations SET amount=501",
            ), False, same("Overpayment of installment")),
            ("wrong_borrower", (
                "UPDATE public.payments SET member_id=(SELECT max(member_id) FROM public.members)",
            ), False, same("Payment ")),
            ("payment_before_contract", (
                "UPDATE public.payments SET paid_at=DATE '2025-12-31'",
            ), False, same("Payment ")),
        ]
        for name, statements, expected, prefixes in cases:
            try:
                with conn.transaction():
                    conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                    conn.execute("SET CONSTRAINTS ALL DEFERRED")
                    for statement in statements:
                        conn.execute(statement)
                    results[name] = compare_outcomes(conn, validators, name, expected, prefixes)
                    # Do not commit intentionally invalid fixtures, even if accepted.
                    raise RollbackFixture()
            except RollbackFixture:
                pass
        _check_trigger_state(conn)
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            audit_tables(conn, base)
        print("PASS - fixture unchanged and operational triggers restored", flush=True)
        return results


def benchmark(config, database, validators):
    """Measure actual DO blocks, not EXPLAIN instrumentation overhead."""
    with psycopg.connect(**config, dbname=database, autocommit=True) as conn:
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            counts = {table: conn.execute(f"SELECT count(*) FROM public.{table}").fetchone()[0]
                      for table in TABLES}
            if counts["members"] != 10000:
                raise AssertionError("Expected the existing 10,000-member stream profile database")
            _check_trigger_state(conn)
            environment = {"postgresql": conn.execute("SELECT version()").fetchone()[0]}
            for name in ("shared_buffers", "work_mem", "effective_cache_size",
                         "random_page_cost", "max_parallel_workers_per_gather",
                         "jit", "plan_cache_mode"):
                environment[name] = conn.execute("SELECT current_setting(%s)", (name,)).fetchone()[0]
            # Same snapshot and settings. One untimed warm-up per variant.
            for statement in validators.values():
                conn.execute(statement)
            samples = []
            for pair in range(4):
                order = ("reference", "combined") if pair % 2 == 0 else ("combined", "reference")
                times = {}
                for name in order:
                    started = perf_counter()
                    conn.execute(validators[name])
                    times[name] = perf_counter() - started
                samples.append({"order": order, "seconds": times})
                print(f"Pair {pair+1}: reference={times['reference']:.3f} s; "
                      f"combined={times['combined']:.3f} s", flush=True)
            medians = {name: median(s["seconds"][name] for s in samples)
                       for name in validators}
            ratios = [s["seconds"]["reference"] / s["seconds"]["combined"] for s in samples]
            plans = {
                "reference": validation_plans(conn, validators["reference"], CHECK_NAMES),
                "combined": validation_plans(conn, validators["combined"], COMBINED_NAMES),
            }
            return dict(database=database, row_counts=counts, environment=environment,
                        samples=samples, median_seconds=medians,
                        median_paired_speedup=median(ratios),
                        median_time_reduction_percent=100*(1-medians["combined"]/medians["reference"]),
                        validation_plans=plans)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=int, default=1)
    parser.add_argument("--profile-database", default="cooperative_credit_profile_10000_stream_1000_1_reference",
                        help="Existing 10,000-member streaming profile database (read only)")
    args = parser.parse_args()
    if not 1 <= args.run <= 999:
        parser.error("run must be 1..999")
    if not args.profile_database.startswith("cooperative_credit_profile_10000_stream_"):
        parser.error("--profile-database must identify a 10,000-member stream profile database")
    destination = ROOT / "results" / f"compare_validation_{args.run}.json"
    if destination.exists():
        parser.error(f"Report already exists: {destination}")
    config = dict(host=input("PostgreSQL host [localhost]: ").strip() or "localhost",
                  port=input("Port [5432]: ").strip() or "5432",
                  user=input("User [postgres]: ").strip() or "postgres",
                  password=getpass("PostgreSQL password: "), connect_timeout=5)
    database = f"cooperative_credit_validation_test_{args.run}"
    validators = scripts()
    fixtures = verify(config, database, validators)
    performance = benchmark(config, args.profile_database, validators)
    report = dict(run=args.run, fixture_database=database, fixtures=fixtures,
                  benchmark=performance)
    with destination.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
    print(f"Median paired speedup: {performance['median_paired_speedup']:.3f}x")
    print(f"Median time reduction: {performance['median_time_reduction_percent']:.2f}%")
    print(f"Report: {destination}")


if __name__ == "__main__":
    main()
