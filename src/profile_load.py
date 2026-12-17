"""Profile the original VAL-02 load without changing validation or planner settings.

Run from repository root: python -m src.profile_load --members 1000
Creates a new isolated database; never deletes or overwrites existing data.
"""
import argparse
import json
import platform
from getpass import getpass
from time import perf_counter

import psycopg
from psycopg import sql

from src.benchmark import ROOT, create_candidates
from src.generate_data import TABLES, generate, load


class ProfileConnection:
    """Observe the existing loader's validation boundary, without changing SQL."""
    def __init__(self, conn):
        self.conn = conn
        self.started = perf_counter()
        self.metrics = {}

    def cursor(self, *args, **kwargs):
        return self.conn.cursor(*args, **kwargs)

    def execute(self, query, *args, **kwargs):
        if query != "SET CONSTRAINTS ALL IMMEDIATE":
            return self.conn.execute(query, *args, **kwargs)

        self.metrics["insertion_seconds"] = perf_counter() - self.started
        # Read planner catalog estimates, without ANALYZE or EXPLAIN.
        self.metrics["planner_catalog_before_validation"] = [
            {"relation": name, "estimated_tuples": tuples, "pages": pages}
            for name, tuples, pages in self.conn.execute("""
                SELECT c.relname, c.reltuples, c.relpages
                FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relkind IN ('r', 'i')
                ORDER BY c.relname
            """).fetchall()
        ]
        print(f"INSERTION: {self.metrics['insertion_seconds']:.3f} s", flush=True)
        print("Starting original deferred validation (all triggers enabled)...", flush=True)
        started = perf_counter()
        result = self.conn.execute(query, *args, **kwargs)
        self.metrics["deferred_validation_seconds"] = perf_counter() - started
        print(f"VALIDATION: {self.metrics['deferred_validation_seconds']:.3f} s", flush=True)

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
    args = parser.parse_args()
    database = f"cooperative_credit_profile_{args.members}"
    config = {
        "host": input("PostgreSQL host [localhost]: ").strip() or "localhost",
        "port": input("Port [5432]: ").strip() or "5432",
        "user": input("User [postgres]: ").strip() or "postgres",
        "password": getpass("PostgreSQL password: "),
        "connect_timeout": 5,
    }
    dataset = generate(42, args.members)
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
            print("Loading original dataset; candidate indexes present.", flush=True)
            observer = ProfileConnection(conn)
            counts = load(observer, dataset)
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
            actual = {r["name"]: r["calls"] for r in metrics["functions"]}
            matches = all(actual.get(name) == n for name, n in expected.items())
        # Keep the isolated database indexed for follow-up query-plan diagnosis.
        report = {
            "database": database, "members": args.members, "seed": 42,
            "row_counts": counts, "environment": environment,
            "expected_calls": expected, "observed_calls_match": matches,
            "profiling": metrics,
        }
    destination = ROOT / "results" / f"profile_load_{args.members}.json"
    destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\nFUNCTION PROFILE (self time excludes other tracked functions):")
    for row in metrics["functions"]:
        print(f"  {row['name']}: {row['calls']} calls; "
              f"self={row['self_ms']:.3f} ms; total={row['total_ms']:.3f} ms")
    print(f"Expected call counts match: {matches}")
    print(f"Report: {destination}")
    if not matches:
        raise RuntimeError("Unexpected call counts; inspect the saved report before interpretation")


if __name__ == "__main__":
    main()
