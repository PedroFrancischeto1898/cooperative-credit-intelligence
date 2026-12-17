"""Compare original indexes with five candidates on isolated synthetic databases.

Run from repository root:
    python -m src.benchmark --members 100 --prepare
    python -m src.benchmark --members 10000 --prepare

--prepare creates a NEW experimental database; omit it to measure an existing
experimental database again. Never deletes databases or touches cooperative_credit.
Candidate indexes are used temporarily during loading to avoid unnecessarily
expensive integrity scans, then removed before the measurement baseline.
"""
import argparse
import json
import platform
from getpass import getpass
from pathlib import Path
from statistics import median
from time import perf_counter

import psycopg
from psycopg import sql

from src.generate_data import TABLES, generate, load

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = (
    ("bench_loans_member", "loans", "member_id"),
    ("bench_loans_branch_date", "loans", "originating_branch_id, contracted_at"),
    ("bench_installments_due", "installments", "due_date"),
    ("bench_payments_date", "payments", "paid_at"),
    ("bench_allocations_installment", "payment_allocations", "installment_id"),
)
QUERIES = {
    "snapshot_totals": """
        SELECT count(*), sum(outstanding_amount), sum(overdue_amount)
        FROM public.installment_snapshot(DATE '2026-12-01')""",
    "branch_indicators": """
        SELECT * FROM public.branch_indicators(DATE '2026-12-01')
        ORDER BY branch_id""",
    "monthly_originations": """
        SELECT * FROM public.monthly_originations(DATE '2024-01-01', DATE '2026-12-01')
        ORDER BY month_start, branch_id""",
    "collection_priorities": """
        SELECT * FROM public.collection_priorities(DATE '2026-12-01')
        ORDER BY member_id""",
    "loans_by_member": """
        SELECT * FROM public.loans
        WHERE member_id = (SELECT min(member_id) FROM public.members)
        ORDER BY loan_id""",
    "loans_by_branch_period": """
        SELECT * FROM public.loans
        WHERE originating_branch_id = (SELECT min(branch_id) FROM public.branches)
          AND contracted_at >= DATE '2025-06-01'
          AND contracted_at < DATE '2025-06-08'
        ORDER BY loan_id""",
    "installments_by_due_period": """
        SELECT * FROM public.installments
        WHERE due_date >= DATE '2025-06-01' AND due_date < DATE '2025-06-08'
        ORDER BY installment_id""",
    "payments_by_period": """
        SELECT * FROM public.payments
        WHERE paid_at >= DATE '2025-06-01' AND paid_at < DATE '2025-06-08'
        ORDER BY payment_id""",
    "allocations_by_installment": """
        SELECT * FROM public.payment_allocations
        WHERE installment_id = (
            SELECT installment_id FROM public.payment_allocations
            ORDER BY payment_id, installment_id LIMIT 1)
        ORDER BY payment_id, installment_id""",
}
EXPLAIN = "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) "


def create_candidates(conn):
    for name, table, columns in CANDIDATES:
        # All names and column lists are fixed source-code constants.
        conn.execute(f"CREATE INDEX {name} ON public.{table} ({columns})")


def drop_candidates(conn):
    for name, _, _ in CANDIDATES:
        conn.execute(f"DROP INDEX public.{name}")


def prepare_database(config, database, members):
    print(f"Creating isolated database {database} (must not already exist).", flush=True)
    with psycopg.connect(**config, dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    with psycopg.connect(**config, dbname=database, autocommit=True) as conn:
        scripts = sorted((ROOT / "sql").glob("[0-9][0-9]_*.sql"))
        if len(scripts) != 10:
            raise RuntimeError("Expected exactly ten main SQL scripts")
        for path in scripts:
            conn.execute(path.read_text(encoding="utf-8"))
        dataset = generate(42, members)
        print("Loading synthetic data with exclusive COPY and set-based financial validation.", flush=True)
        started = perf_counter()
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            create_candidates(conn)
            counts = load(conn, dataset)
            drop_candidates(conn)
        print(f"Preparation completed in {perf_counter() - started:.2f} s", flush=True)
        print(counts, flush=True)
        conn.execute("ANALYZE")


def index_names(node):
    names = []
    if "Index Name" in node:
        names.append(node["Index Name"])
    for child in node.get("Plans", []):
        names.extend(index_names(child))
    return sorted(set(names))


def measure(conn, repetitions, expected=None):
    results, outputs = {}, {}
    for name, query in QUERIES.items():
        # Compare actual ordered result tuples exactly, outside timed executions.
        rows = conn.execute(query).fetchall()
        outputs[name] = rows
        if expected is not None and rows != expected[name]:
            raise AssertionError(f"Query results changed with indexing: {name}")
        # One untimed warmup plus repeated warm-cache measurements.
        conn.execute(EXPLAIN + query).fetchone()
        plans = [conn.execute(EXPLAIN + query).fetchone()[0][0]
                 for _ in range(repetitions)]
        elapsed = [p["Execution Time"] for p in plans]
        results[name] = {
            "rows": len(rows),
            "execution_ms": elapsed,
            "median_execution_ms": median(elapsed),
            "median_planning_ms": median(p.get("Planning Time", 0) for p in plans),
            "median_shared_hits": median(p["Plan"].get("Shared Hit Blocks", 0)
                                         for p in plans),
            "median_shared_reads": median(p["Plan"].get("Shared Read Blocks", 0)
                                          for p in plans),
            "visible_indexes": sorted({idx for p in plans
                                       for idx in index_names(p["Plan"])}),
            "plans": plans,
        }
        print(f"  {name}: {median(elapsed):.3f} ms; {len(rows)} result rows",
              flush=True)
    return results, outputs


def run_benchmark(config, database, members, repetitions):
    with psycopg.connect(**config, dbname=database) as conn:
        try:
            current = conn.execute("SELECT current_database()").fetchone()[0]
            if current != database or not current.startswith("cooperative_credit_bench_"):
                raise RuntimeError("Refusing to benchmark a non-experimental database")
            counts = {t: conn.execute(f"SELECT count(*) FROM public.{t}").fetchone()[0]
                      for t in TABLES}
            if counts["members"] != members:
                raise RuntimeError("Experimental database has unexpected member count")
            # This benchmark requires only the PK/UNIQUE indexes at baseline.
            additional = conn.execute("""
                SELECT indexrelid::regclass::text
                FROM pg_index
                JOIN pg_class ON pg_class.oid = indrelid
                JOIN pg_namespace ON pg_namespace.oid = pg_class.relnamespace
                WHERE nspname = 'public' AND NOT indisunique
            """).fetchall()
            if additional:
                raise RuntimeError(f"Unexpected existing nonunique indexes: {additional}")
            environment = {"postgresql": conn.execute("SELECT version()").fetchone()[0],
                           "python": platform.python_version(), "platform": platform.platform()}
            for key in ("shared_buffers", "work_mem", "effective_cache_size",
                        "random_page_cost", "max_parallel_workers_per_gather", "jit"):
                environment[key] = conn.execute(
                    "SELECT current_setting(%s)", (key,)).fetchone()[0]
            print("BASELINE: PK/UNIQUE only", flush=True)
            baseline, expected = measure(conn, repetitions)
            started = perf_counter()
            create_candidates(conn)
            build_seconds = perf_counter() - started
            sizes = {name: conn.execute("SELECT pg_relation_size(%s::regclass)",
                                        (f"public.{name}",)).fetchone()[0]
                     for name, _, _ in CANDIDATES}
            print("INDEXED: five additional indexes", flush=True)
            indexed, _ = measure(conn, repetitions, expected)
            report = {
                "database": database, "seed": 42, "members": members,
                "row_counts": counts, "reference_date": "2026-12-01",
                "repetitions": repetitions, "environment": environment,
                "candidate_index_bytes": sizes, "index_build_seconds": build_seconds,
                "ordered_results_equal": True,
                "baseline": baseline, "indexed": indexed,
            }
        finally:
            # Candidate-index DDL is transactional. Always return to baseline.
            conn.rollback()
    destination = ROOT / "results" / f"benchmark_{members}.json"
    destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("RESULTS: baseline -> indexed (median server execution time)", flush=True)
    for name in QUERIES:
        a = baseline[name]["median_execution_ms"]
        b = indexed[name]["median_execution_ms"]
        change = f"{(a-b)/a*100:+.1f}%" if a else "undefined"
        print(f"  {name}: {a:.3f} -> {b:.3f} ms; reduction {change}", flush=True)
    print(f"Candidate index storage: {sum(sizes.values()):,} bytes")
    print("SUCCESS: all query results equal; experimental indexes rolled back.")
    print(f"Report: {destination}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--members", type=int, choices=(100, 10000), required=True)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--repetitions", type=int, default=5)
    args = parser.parse_args()
    if not 3 <= args.repetitions <= 30:
        parser.error("--repetitions must be between 3 and 30")
    database = f"cooperative_credit_bench_{args.members}"
    config = {
        "host": input("PostgreSQL host [localhost]: ").strip() or "localhost",
        "port": input("Port [5432]: ").strip() or "5432",
        "user": input("User [postgres]: ").strip() or "postgres",
        "password": getpass("PostgreSQL password: "),
        "connect_timeout": 5,
    }
    if args.prepare:
        prepare_database(config, database, args.members)
    run_benchmark(config, database, args.members, args.repetitions)


if __name__ == "__main__":
    main()
