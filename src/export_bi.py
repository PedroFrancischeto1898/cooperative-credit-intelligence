"""Export the existing SQL analytical model for offline BI.

Read-only consistent snapshot, ordered UTF-8 CSVs; no new financial calculations.
Run from repository root: python -m src.export_bi
"""
import argparse
import csv
from datetime import date
from getpass import getpass
from pathlib import Path
from tempfile import TemporaryDirectory

import psycopg
from psycopg import sql

from src.generate_data import REFERENCE_DATE

ROOT = Path(__file__).resolve().parents[1]
START_DATE = date(2024, 1, 1)

# Each result is ordered by its declared grain (see docs/EXPORTS.md).
QUERIES = {
    "installment_snapshot": "SELECT * FROM public.installment_snapshot({as_of}) ORDER BY installment_id",
    "branch_indicators": "SELECT * FROM public.branch_indicators({as_of}) ORDER BY branch_id",
    "branch_aging": "SELECT * FROM public.branch_aging({as_of}) ORDER BY branch_id, aging_order",
    "collection_priorities": "SELECT * FROM public.collection_priorities({as_of}) ORDER BY member_id",
    "monthly_originations": "SELECT * FROM public.monthly_originations({start}, {as_of}) ORDER BY month_start, branch_id",
    "product_indicators": "SELECT * FROM public.product_indicators({as_of}) ORDER BY product_id",
    "amortization_indicators": "SELECT * FROM public.amortization_indicators({as_of}) ORDER BY amortization_system",
    "contractual_receivables": "SELECT * FROM public.contractual_receivables({as_of}) ORDER BY branch_id, period_type, month_start",
    "monthly_receipts": "SELECT * FROM public.monthly_receipts({start}, {as_of}) ORDER BY month_start, branch_id",
    "branches": "SELECT * FROM public.branches ORDER BY branch_id",
    "credit_products": "SELECT * FROM public.credit_products ORDER BY product_id",
    "members": "SELECT * FROM public.members ORDER BY member_id",
    "loans": "SELECT * FROM public.loans WHERE contracted_at <= {as_of} ORDER BY loan_id",
}


def export_csv(conn, path, query):
    statement = sql.SQL("COPY ({}) TO STDOUT WITH (FORMAT CSV, HEADER true, ENCODING 'UTF8')").format(query)
    with path.open("wb") as out, conn.cursor() as cur:
        with cur.copy(statement) as copy:
            for block in copy:
                out.write(block)
    # Count CSV records rather than physical lines (quoted fields may contain newlines).
    with path.open(encoding="utf-8", newline="") as source:
        rows = csv.reader(source)
        next(rows)
        return sum(1 for _ in rows)


def export_portfolio(conn, destination, start, as_of):
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite {destination}")
    if not START_DATE <= start <= as_of <= REFERENCE_DATE:
        raise ValueError("Require 2024-01-01 <= start <= as-of <= synthetic cutoff")
    destination.parent.mkdir(parents=True, exist_ok=True)
    counts = {}
    with TemporaryDirectory(prefix=".export-", dir=destination.parent) as tmp:
        staging = Path(tmp) / "portfolio"
        staging.mkdir()
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            conn.execute("SET LOCAL DateStyle TO 'ISO, YMD'")
            for name, template in QUERIES.items():
                query = sql.SQL(template).format(start=sql.Literal(start), as_of=sql.Literal(as_of))
                counts[name] = export_csv(conn, staging / f"{name}.csv", query)
        if destination.exists():
            raise FileExistsError(f"Refusing to overwrite {destination}")
        staging.rename(destination)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="cooperative_credit",
                        help="Existing project database (default: cooperative_credit)")
    parser.add_argument("--start", type=date.fromisoformat, default=START_DATE)
    parser.add_argument("--as-of", type=date.fromisoformat, default=REFERENCE_DATE)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not START_DATE <= args.start <= args.as_of <= REFERENCE_DATE:
        parser.error("Require 2024-01-01 <= start <= as-of <= 2026-12-01")
    destination = args.output or ROOT / "exports" / f"portfolio_{args.start}_{args.as_of}"
    if destination.exists():
        parser.error(f"Refusing to overwrite {destination}")
    config = dict(host=input("PostgreSQL host [localhost]: ").strip() or "localhost",
                  port=input("Port [5432]: ").strip() or "5432",
                  user=input("User [postgres]: ").strip() or "postgres",
                  password=getpass("PostgreSQL password: "), connect_timeout=5)
    with psycopg.connect(**config, dbname=args.database, autocommit=True) as conn:
        counts = export_portfolio(conn, destination, args.start, args.as_of)
    for name, count in counts.items():
        print(f"{name}.csv: {count} rows")
    print(f"SUCCESS: {len(counts)} CSV files; start={args.start}; reference_date={args.as_of}")
    print(f"Export directory: {destination.resolve()}")


if __name__ == "__main__":
    main()
