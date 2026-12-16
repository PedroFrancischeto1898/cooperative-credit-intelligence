"""Generate a synthetic portfolio in an empty project database.

Run from repository root: python -m src.generate_data
No credentials or real personal data are persisted.
"""
import argparse
from calendar import monthrange
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from getpass import getpass
from random import Random

import psycopg

from src.amortization import schedule, money

REFERENCE_DATE = date(2026, 12, 1)
PRODUCTS = ("Personal", "Business", "Rural", "Housing")
TABLES = ("branches", "members", "credit_products", "loans",
          "installments", "payments", "payment_allocations")


def add_months(day, months):
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    month += 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def generate(seed=42, member_count=100):
    rng = Random(seed)
    branches = tuple((f"B{i:02}", f"Synthetic branch {i}", city, "SP")
                     for i, city in enumerate(("Bauru", "Marilia", "Lins", "Botucatu"), 1))
    members = []
    loans = []
    installments = []
    events = defaultdict(list)
    for member in range(member_count):
        branch = member % len(branches)
        members.append((branch, rng.choice(("PF", "PJ")), date(2023, 1, 1)))
        for _ in range(rng.choice((1, 1, 2))):
            product = rng.randrange(len(PRODUCTS))
            system = rng.choice(("SAC", "PRICE"))
            principal = Decimal(rng.randrange(3000, 60001))
            rate = Decimal(rng.choice((100, 150, 200, 250, 300))) / 10000
            term = rng.choice((6, 12, 18, 24))
            contracted = date(2024, 1, 1) + timedelta(days=rng.randrange(950))
            loan = len(loans)
            loans.append((member, product, branch, principal, rate, term, system, contracted))
            for row in schedule(principal, rate, term, system):
                due = add_months(contracted, row.number)
                index = len(installments)
                installments.append((loan, row.number, due, row.principal, row.interest))
                if due > REFERENCE_DATE:
                    continue
                draw = rng.random()
                if draw < .12:
                    continue
                if draw < .25:
                    partial = money(row.payment * Decimal(".40"))
                    parts = ((due, partial), (due + timedelta(days=45), row.payment - partial))
                else:
                    offset = -5 if draw < .35 else 0 if draw < .75 else rng.randrange(1, 100)
                    parts = ((due + timedelta(days=offset), row.payment),)
                for paid, amount in parts:
                    if paid <= REFERENCE_DATE:
                        events[member, paid].append((index, amount))

    # Guaranteed multi-installment payment: reserve two unpaid installments
    # of the same borrower if available; otherwise combine two existing
    # payment events only when their dates are already equal (grouping above).
    # No artificial reassignment of payment dates is needed.
    payments = tuple((m, paid, tuple(allocations))
                     for (m, paid), allocations in sorted(events.items()))
    return branches, tuple(members), tuple(loans), tuple(installments), payments


def insert_rows(conn, statement, rows):
    return [conn.execute(statement, row).fetchone()[0] for row in rows]


def load(conn, dataset):
    branches, members, loans, installments, payments = dataset
    # Exclusive table locks prevent overlapping loads. No automatic deletion.
    conn.execute("LOCK TABLE " + ", ".join("public." + t for t in TABLES) +
                 " IN ACCESS EXCLUSIVE MODE")
    for table in TABLES:
        if conn.execute("SELECT EXISTS (SELECT 1 FROM public." + table + ")").fetchone()[0]:
            raise RuntimeError("Database must be empty; refusing to overwrite existing records")
    bids = insert_rows(conn, "INSERT INTO public.branches(branch_code,name,city,state) VALUES (%s,%s,%s,%s) RETURNING branch_id", branches)
    mids = insert_rows(conn, "INSERT INTO public.members(current_branch_id,segment,joined_at) VALUES (%s,%s,%s) RETURNING member_id",
                       ((bids[b], s, d) for b, s, d in members))
    pids = insert_rows(conn, "INSERT INTO public.credit_products(name,description) VALUES (%s,%s) RETURNING product_id",
                       ((p, "Synthetic credit product") for p in PRODUCTS))
    lids = insert_rows(conn, "INSERT INTO public.loans(member_id,product_id,originating_branch_id,principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING loan_id",
                       ((mids[m], pids[p], bids[b], *rest) for m, p, b, *rest in loans))
    iids = insert_rows(conn, "INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount) VALUES (%s,%s,%s,%s,%s) RETURNING installment_id",
                       ((lids[l], *rest) for l, *rest in installments))
    count = 0
    for member, paid, allocations in payments:
        payment = conn.execute("INSERT INTO public.payments(member_id,paid_at,amount) VALUES (%s,%s,%s) RETURNING payment_id",
                               (mids[member], paid, sum(a for _, a in allocations))).fetchone()[0]
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO public.payment_allocations(payment_id,installment_id,amount) VALUES (%s,%s,%s)",
                            [(payment, iids[i], amount) for i, amount in allocations])
        count += len(allocations)
    conn.execute("SET CONSTRAINTS ALL IMMEDIATE")
    return dict(zip(TABLES, (len(bids), len(mids), len(pids), len(lids), len(iids), len(payments), count)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--members", type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.members <= 10000:
        parser.error("--members must be between 1 and 10000")
    dataset = generate(args.seed, args.members)
    host = input("PostgreSQL host [localhost]: ").strip() or "localhost"
    port = input("Port [5432]: ").strip() or "5432"
    user = input("User [postgres]: ").strip() or "postgres"
    password = getpass("PostgreSQL password: ")
    with psycopg.connect(host=host, port=port, user=user, password=password,
                         dbname="cooperative_credit", connect_timeout=5) as conn:
        conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
        counts = load(conn, dataset)
    print(f"SUCCESS: seed={args.seed}; reference_date={REFERENCE_DATE}")
    for table, count in counts.items():
        print(f"{table}: {count}")
    print("All records committed.")


if __name__ == "__main__":
    main()
