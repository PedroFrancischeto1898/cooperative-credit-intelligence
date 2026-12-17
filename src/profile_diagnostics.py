"""Read-only diagnostics; deliberately separate from the timed load."""
import gc
import re
import tracemalloc

from src.audit_data import audit_tables
from src.generate_data import VALIDATION_SQL, generate

CHECK_NAMES = (
    "loan_schedule", "due_date", "payment_total",
    "installment_overpayment", "payment_borrower_date",
)


def validation_queries(source, names=CHECK_NAMES):
    """Extract the named SELECT INTO bad statements from the project SQL.

    This is not a general SQL parser. Fail if the known audit layout changes;
    remove only the PL/pgSQL INTO target, keeping LIMIT and all predicates.
    """
    pattern = r"(?im)^\s*SELECT\s+([\w.]+)\s+INTO\s+bad\s*\n([\s\S]*?)\bLIMIT\s+1\s*;"
    matches = re.findall(pattern, source)
    if len(matches) != len(names) or len(re.findall(r"\bINTO\s+bad\b", source, re.I)) != len(names):
        raise ValueError("Unexpected bulk validation SQL structure")
    return dict(zip(names, (
        f"SELECT {column}\n{body}LIMIT 1" for column, body in matches
    )))


def validation_plans(conn, source=None, names=CHECK_NAMES):
    """Replay exact SELECTs post-commit; not the original nested PL/pgSQL plans."""
    if source is None:
        source = VALIDATION_SQL.read_text(encoding="utf-8")
    queries = validation_queries(source, names)
    return {
        name: conn.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + query).fetchone()[0][0]
        for name, query in queries.items()
    }


def trace_python_memory(conn, members):
    """Trace Python allocations only, not process RSS or PostgreSQL memory.

    Regenerate after the untraced timings; keep the expected dataset live
    through the audit as in the actual pipeline. Reset peak between phases.
    """
    gc.collect()
    if tracemalloc.is_tracing():
        raise RuntimeError("Memory tracing must not already be enabled")
    tracemalloc.start(1)
    try:
        dataset = generate(42, members)
        retained, generation_peak = tracemalloc.get_traced_memory()
        tracemalloc.reset_peak()
        audit_start, _ = tracemalloc.get_traced_memory()
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            audit_tables(conn, dataset)
        _, audit_peak = tracemalloc.get_traced_memory()
        return {
            "generation_peak_bytes": generation_peak,
            "dataset_retained_bytes": retained,
            "audit_total_peak_bytes": audit_peak,
            "audit_incremental_peak_bytes": max(0, audit_peak - audit_start),
        }
    finally:
        tracemalloc.stop()
