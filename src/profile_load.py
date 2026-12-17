"""Profile VAL-02 load, isolating the effect of pre-validation ANALYZE.

Run from repository root (sequentially, on the same machine):
    python -m src.profile_load --members 1000 --mode baseline --run 1
    python -m src.profile_load --members 1000 --mode analyze --run 1
Each run creates a new isolated database and report. No existing data is deleted.
The baseline/analyze modes retain the original loader. The bulk mode uses COPY
and full set-based validation with the same candidate indexes and isolation.
"""
import argparse
import json
import platform
from getpass import getpass
from time import perf_counter

import psycopg
from psycopg import sql

from src.benchmark import ROOT, create_candidates
from src.generate_data import TABLES, generate, load, load_original
from src.audit_data import audit_tables
from src.profile_diagnostics import validation_plans, trace_python_memory


class ProfileConnection:
    """Observe the original loader, optionally analyzing just before validation."""
    def __init__(self, conn, mode):
        self.conn = conn
        self.mode = mode
        self.started = perf_counter()
        self.metrics = {}

    def cursor(self, *args, **kwargs):
        return self.conn.cursor(*args, **kwargs)

    def catalog(self):
        return [
            {"relation": name, "estimated_tuples": tuples, "pages": pages}
            for name, tuples, pages in self.conn.execute("""
                SELECT c.relname, c.reltuples, c.relpages
                FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relkind IN ('r', 'i')
                ORDER BY c.relname
            """).fetchall()
        ]
    def execute(self, query, *args, **kwargs):
        if query != "SET CONSTRAINTS ALL IMMEDIATE":
            return self.conn.execute(query, *args, **kwargs)

        self.metrics["insertion_seconds"] = perf_counter() - self.started
        print(f"INSERTION: {self.metrics['insertion_seconds']:.3f} s", flush=True)
        self.metrics["planner_catalog_before_intervention"] = self.catalog()
        self.metrics["analyze_seconds"] = 0.0
        if self.mode == "analyze":
            print("ANALYZE before validation (same transaction)...", flush=True)
            started = perf_counter()
            self.conn.execute("ANALYZE " + ", ".join("public." + t for t in TABLES))
            self.metrics["analyze_seconds"] = perf_counter() - started
        self.metrics["planner_catalog_before_validation"] = self.catalog()
        print(f"ANALYZE: {self.metrics['analyze_seconds']:.3f} s", flush=True)
        print("Starting original deferred validation (all triggers enabled)...", flush=True)
        started = perf_counter()
        result = self.conn.execute(query, *args, **kwargs)
        self.metrics["deferred_validation_seconds"] = perf_counter() - started
        print(f"VALIDATION: {self.metrics['deferred_validation_seconds']:.3f} s", flush=True)
        self.metrics["analyze_plus_validation_seconds"] = (
            self.metrics["analyze_seconds"] + self.metrics["deferred_validation_seconds"]
        )
        self.metrics["insertion_plus_analyze_plus_validation_seconds"] = (
            self.metrics["insertion_seconds"] + self.metrics["analyze_plus_validation_seconds"]
        )

        # The view reports calls in this transaction, without waiting for commit.
        self.metrics["functions"] = [
            {"name": name, "calls": calls, "total_ms": total, "self_ms": own,
             "mean_self_ms": own / calls if calls else None}
            for name, calls, total, own in self.conn.execute("""
                SELECT funcname, calls, total_time, self_time
                FROM pg_stat_xact_user_functions
                WHERE schemaname = 'public' AND calls > 0
                ORDER BY self_time DESC, funcname
            """).fetchall()
        ]
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--members", type=int, choices=(100, 1000, 10000), default=1000)
    parser.add_argument("--mode", choices=("baseline", "analyze", "bulk"), default="baseline")
    parser.add_argument("--run", type=int, default=1)
    parser.add_argument("--diagnostics", action="store_true",
                        help="Bulk-only: phase timings, separate Python memory pass and validation plans")
    args = parser.parse_args()
    if args.diagnostics and args.mode != "bulk":
        parser.error("--diagnostics requires --mode bulk")
    if not 1 <= args.run <= 999:
        parser.error("--run must be between 1 and 999")
    suffix = f"{args.members}_{args.mode}_{args.run}"
    if args.diagnostics:
        suffix += "_diag"
    database = f"cooperative_credit_profile_{suffix}"
    destination = ROOT / "results" / f"profile_load_{suffix}.json"
    if destination.exists():
        parser.error(f"Report already exists: {destination}; select another --run")
    config = {
        "host": input("PostgreSQL host [localhost]: ").strip() or "localhost",
        "port": input("Port [5432]: ").strip() or "5432",
        "user": input("User [postgres]: ").strip() or "postgres",
        "password": getpass("PostgreSQL password: "),
        "connect_timeout": 5,
    }
    generation_started = perf_counter()
    dataset = generate(42, args.members)
    generation_seconds = perf_counter() - generation_started
    diagnostics = {} if args.diagnostics else None
    print(f"Creating NEW isolated database: {database}", flush=True)
    with psycopg.connect(**config, dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
    with psycopg.connect(**config, dbname=database, autocommit=True) as conn:
        for filename in ("01_schema.sql", "02_integrity.sql"):
            conn.execute((ROOT / "sql" / filename).read_text(encoding="utf-8"))
        environment = {"postgresql": conn.execute("SELECT version()").fetchone()[0],
                       "python": platform.python_version(), "platform": platform.platform()}
        for name in ("shared_buffers", "work_mem", "effective_cache_size",
                     "random_page_cost", "max_parallel_workers_per_gather",
                     "jit", "plan_cache_mode"):
            environment[name] = conn.execute("SELECT current_setting(%s)", (name,)).fetchone()[0]
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            conn.execute("SET LOCAL track_functions = 'pl'")
            create_candidates(conn)
            print(f"Loading {args.mode} dataset; candidate indexes present.", flush=True)
            load_started = perf_counter()
            if args.mode == "bulk":
                metrics = {}
                detail = {} if args.diagnostics else None
                counts = load(conn, dataset, metrics=metrics, detail_metrics=detail)
                if diagnostics is not None:
                    diagnostics["insertion_breakdown_seconds"] = detail
                metrics["functions"] = [
                    {"name": name, "calls": calls, "total_ms": total, "self_ms": own,
                     "mean_self_ms": own / calls if calls else None}
                    for name, calls, total, own in conn.execute("""
                        SELECT funcname, calls, total_time, self_time
                        FROM pg_stat_xact_user_functions
                        WHERE schemaname = 'public' AND calls > 0
                        ORDER BY self_time DESC, funcname
                    """).fetchall()
                ]
                for key in ("insertion_seconds", "analyze_seconds", "deferred_validation_seconds",
                            "trigger_restore_seconds"):
                    print(f"{key}: {metrics[key]:.3f} s", flush=True)
            else:
                observer = ProfileConnection(conn, args.mode)
                counts = load_original(observer, dataset)
                metrics = observer.metrics
                if "functions" not in metrics:
                    raise RuntimeError("Original validation boundary was not observed")
            expected = {
                "check_loan": counts["loans"] + counts["installments"],
                "check_payment": counts["payments"] + counts["payment_allocations"],
                "check_installment": counts["installments"] + counts["payment_allocations"],
                "validate_financial_write": sum(counts[t] for t in TABLES[3:]),
                "lock_financial_write": sum(counts[t] for t in TABLES[3:]),
            }
            if args.mode == "bulk":
                expected = dict.fromkeys(expected, 0)
            actual = {r["name"]: r["calls"] for r in metrics["functions"]}
            matches = all(actual.get(name, 0) == n for name, n in expected.items())
        metrics["load_through_commit_seconds"] = perf_counter() - load_started
        if args.mode == "bulk":
            # Outside the timed interval; compare every business field/relationship.
            audit_started = perf_counter()
            with conn.transaction():
                conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                audit_tables(conn, dataset)
            audit_seconds = perf_counter() - audit_started
            if diagnostics is not None:
                diagnostics["generation_seconds"] = generation_seconds
                diagnostics["audit_seconds"] = audit_seconds
                diagnostics["generation_load_audit_seconds"] = (
                    generation_seconds + metrics["load_through_commit_seconds"] + audit_seconds)
                # Do not retain the first portfolio during the traced repetition.
                del dataset
                print("Collecting validation plans (outside load timing)...", flush=True)
                with conn.transaction():
                    conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                    diagnostics["validation_plans"] = validation_plans(conn)
                print("Tracing Python memory in a separate generation/audit pass...", flush=True)
                diagnostics["python_memory"] = trace_python_memory(conn, args.members)
        # Keep the isolated database indexed for follow-up query-plan diagnosis.
        report = {
            "database": database, "members": args.members, "seed": 42,
            "mode": args.mode, "run": args.run,
            "row_counts": counts, "environment": environment,
            "expected_calls": expected, "observed_calls_match": matches,
            "profiling": metrics,
            "bulk_row_audit_passed": True if args.mode == "bulk" else None,
        }
        if diagnostics is not None:
            report["diagnostics"] = diagnostics
    with destination.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
    print("\nFUNCTION PROFILE (self time excludes other tracked functions):")
    for row in metrics["functions"]:
        print(f"  {row['name']}: {row['calls']} calls; "
              f"self={row['self_ms']:.3f} ms; total={row['total_ms']:.3f} ms")
    print(f"ANALYZE + validation: {metrics['analyze_plus_validation_seconds']:.3f} s")
    print(f"Expected call counts match: {matches}")
    if diagnostics is not None:
        print("\nDIAGNOSTICS:")
        for key, seconds in diagnostics["insertion_breakdown_seconds"].items():
            print(f"  {key}: {seconds:.3f} s")
        for key in ("generation_seconds", "audit_seconds", "generation_load_audit_seconds"):
            print(f"  {key}: {diagnostics[key]:.3f} s")
        for key, size in diagnostics["python_memory"].items():
            print(f"  {key}: {size / 1024**2:.2f} MiB")
        for name, item in diagnostics["validation_plans"].items():
            plan = item["Plan"]
            print(f"  {name}: {item.get('Execution Time', 0):.3f} ms; "
                  f"temp read/write={plan.get('Temp Read Blocks', 0)}/"
                  f"{plan.get('Temp Written Blocks', 0)} blocks")
    print(f"Report: {destination}")
    if not matches:
        raise RuntimeError("Unexpected call counts; inspect the saved report before interpretation")


if __name__ == "__main__":
    main()
