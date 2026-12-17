"""Recommended deterministic initial portfolio load using the tested stream pipeline."""
import argparse
from getpass import getpass

import psycopg

from src.generate_data import REFERENCE_DATE
from src.stream_load import load_stream


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="cooperative_credit",
                        help="Existing project database (default: cooperative_credit)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--members", type=int, default=100)
    parser.add_argument("--batch-size", type=int, default=1000)
    args = parser.parse_args()
    if not 1 <= args.members <= 100000:
        parser.error("--members must be between 1 and 100000")
    if not 1 <= args.batch_size <= 10000:
        parser.error("--batch-size must be between 1 and 10000")
    config = dict(host=input("PostgreSQL host [localhost]: ").strip() or "localhost",
                  port=input("Port [5432]: ").strip() or "5432",
                  user=input("User [postgres]: ").strip() or "postgres",
                  password=getpass("PostgreSQL password: "), connect_timeout=5)
    with psycopg.connect(**config, dbname=args.database, autocommit=True) as conn:
        with conn.transaction():
            conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            counts = load_stream(conn, args.seed, args.members, args.batch_size,
                                 validator="combined")
    print(f"SUCCESS: seed={args.seed}; reference_date={REFERENCE_DATE}")
    for table, count in counts.items():
        print(f"{table}: {count}")
    print("All records committed.")


if __name__ == "__main__":
    main()
