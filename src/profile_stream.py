"""Compare the streaming pipeline with existing bulk diagnostic reports."""
import argparse
import gc
import json
import platform
import tracemalloc
from getpass import getpass
from time import perf_counter

import psycopg
from psycopg import sql

from src.benchmark import ROOT, create_candidates
from src.profile_diagnostics import validation_plans
from src.stream_load import audit_stream, iter_batches, load_stream
from src.validation_variants import VARIANTS, variant


def memory_pass(conn, members, batch_size):
    """Separate traced generation and full audit, not server/RSS memory."""
    gc.collect()
    tracemalloc.start(1)
    try:
        for batch in iter_batches(42, members, batch_size):
            del batch
        _, generation_peak = tracemalloc.get_traced_memory()
        tracemalloc.reset_peak()
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            audit_stream(conn, 42, members, batch_size)
        _, audit_peak = tracemalloc.get_traced_memory()
        return {"generation_peak_bytes": generation_peak, "audit_total_peak_bytes": audit_peak}
    finally:
        tracemalloc.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--members", type=int, choices=(100, 1000, 10000, 100000), required=True)
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--run", type=int, default=1)
    parser.add_argument("--validator", choices=tuple(VARIANTS), default="combined")
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 10000 or not 1 <= args.run <= 999:
        parser.error("batch-size must be 1..10000 and run 1..999")
    suffix = f"{args.members}_stream_{args.batch_size}_{args.run}_{args.validator}"
    database = f"cooperative_credit_profile_{suffix}"
    destination = ROOT / "results" / f"profile_load_{suffix}.json"
    if destination.exists():
        parser.error(f"Report already exists: {destination}")
    config = dict(host=input("PostgreSQL host [localhost]: ").strip() or "localhost",
                  port=input("Port [5432]: ").strip() or "5432",
                  user=input("User [postgres]: ").strip() or "postgres",
                  password=getpass("PostgreSQL password: "), connect_timeout=5)
    with psycopg.connect(**config, dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    with psycopg.connect(**config, dbname=database, autocommit=True) as conn:
        for name in ("01_schema.sql", "02_integrity.sql"):
            conn.execute((ROOT / "sql" / name).read_text(encoding="utf-8"))
        environment = dict(postgresql=conn.execute("SELECT version()").fetchone()[0],
                           python=platform.python_version(), platform=platform.platform())
        for name in ("shared_buffers", "work_mem", "effective_cache_size", "random_page_cost",
                     "max_parallel_workers_per_gather", "jit", "plan_cache_mode"):
            environment[name] = conn.execute("SELECT current_setting(%s)", (name,)).fetchone()[0]
        metrics = {}
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            conn.execute("SET LOCAL track_functions = 'pl'")
            create_candidates(conn)
            started = perf_counter()
            counts = load_stream(conn, 42, args.members, args.batch_size,
                                 metrics=metrics, validator=args.validator)
            functions = conn.execute("""
                SELECT funcname, calls FROM pg_stat_xact_user_functions
                WHERE schemaname='public' AND calls>0
            """).fetchall()
            if any(name in {"check_loan", "check_payment", "check_installment",
                            "validate_financial_write", "lock_financial_write"}
                   for name, calls in functions):
                raise AssertionError("Unexpected financial trigger calls")
        metrics["generation_load_through_commit_seconds"] = perf_counter() - started
        started = perf_counter()
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            if audit_stream(conn, 42, args.members, args.batch_size) != counts:
                raise AssertionError("Stream counts differ")
        metrics["audit_seconds"] = perf_counter() - started
        metrics["generation_load_audit_seconds"] = (metrics["generation_load_through_commit_seconds"]
                                                     + metrics["audit_seconds"])
        print("Collecting validation plans and separate Python memory measurements...", flush=True)
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            path, names = variant(args.validator)
            plans = validation_plans(conn, path.read_text(encoding="utf-8"), names)
        memory = memory_pass(conn, args.members, args.batch_size)
    report = dict(database=database, members=args.members, batch_size=args.batch_size, seed=42,
                  mode="stream", validator=args.validator, run=args.run,
                  row_counts=counts, environment=environment,
                  observed_calls_match=True, functions=functions, bulk_row_audit_passed=True,
                  profiling=metrics, validation_plans=plans, python_memory=memory)
    with destination.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
    for key, value in metrics.items():
        print(f"{key}: {value:.3f}" if key != "batch_count" else f"{key}: {value}")
    for key, value in memory.items():
        print(f"{key}: {value / 1024**2:.2f} MiB")
    print(f"Report: {destination}")


if __name__ == "__main__":
    main()
