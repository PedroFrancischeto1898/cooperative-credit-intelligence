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
from pathlib import Path
from time import perf_counter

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

    # Group payment events with the same borrower and date. This can produce
    # multi-installment payments without changing payment dates. Their presence
    # and count depend on the generated portfolio; they are not guaranteed.
    payments = tuple((m, paid, tuple(allocations))
                     for (m, paid), allocations in sorted(events.items()))
    return branches, tuple(members), tuple(loans), tuple(installments), payments


def insert_rows(conn, statement, rows):
    return [conn.execute(statement, row).fetchone()[0] for row in rows]


def load_original(conn, dataset):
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


FINANCIAL_TABLES = TABLES[3:]
FINANCIAL_TRIGGERS = ("financial_lock", "financial_validate")
VALIDATION_SQL = Path(__file__).resolve().parents[1] / "sql" / "validate_bulk.sql"


def _check_trigger_state(conn, enabled=True):
    """Fail closed on unexpected trigger configuration in the project schema."""
    rows = conn.execute("""
        SELECT c.relname, t.tgname, t.tgenabled, t.tgisinternal
        FROM pg_trigger t
        JOIN pg_class c ON c.oid = t.tgrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relname = ANY(%s)
    """, (list(TABLES),)).fetchall()
    states = {(table, name): state for table, name, state, internal in rows
              if not internal}
    expected = "O" if enabled else "D"
    for table in FINANCIAL_TABLES:
        for name in FINANCIAL_TRIGGERS:
            if states.get((table, name)) != expected:
                raise RuntimeError(f"Unexpected trigger state: {table}.{name}")
        if states.get((table, "financial_no_truncate")) != "O":
            raise RuntimeError(f"Missing or disabled truncate guard on {table}")
    if any(state not in ("O", "A") for _, _, state, internal in rows if internal):
        raise RuntimeError("Native constraint triggers must remain enabled")


def _set_financial_triggers(conn, enabled):
    action = "ENABLE" if enabled else "DISABLE"
    for table in FINANCIAL_TABLES:
        for trigger in FINANCIAL_TRIGGERS:
            # Fixed identifiers, not user input. Never DISABLE TRIGGER ALL.
            conn.execute(f"ALTER TABLE public.{table} {action} TRIGGER {trigger}")
    _check_trigger_state(conn, enabled)


def _reserve_ids(conn, table, column, count):
    """Advance the existing identity sequence; do not assume it starts at 1."""
    rows = conn.execute("""
        SELECT nextval(pg_get_serial_sequence(%s, %s)::regclass)
        FROM generate_series(1, %s)
    """, (f"public.{table}", column, count)).fetchall()
    return sorted(row[0] for row in rows)


def _copy_rows(conn, table, columns, rows):
    # Table and column names are fixed source-code constants.
    with conn.cursor() as cur:
        with cur.copy(f"COPY public.{table} ({columns}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)


def validate_bulk(conn):
    """Validate all custom financial invariants of the installed schema."""
    conn.execute(VALIDATION_SQL.read_text(encoding="utf-8"))


def load(conn, dataset, *, metrics=None, detail_metrics=None):
    """Exclusive, atomic initial load; requires the installed project schema.

    The caller must be a table owner (or administrator). Native constraints stay
    enabled. Only the named financial triggers are suspended, under exclusive
    locks, and the same financial rules are checked before restoring them.
    A nested transaction/savepoint protects callers who catch an exception.
    Identity sequences, like those of the original loader, can advance on rollback.
    """
    branches, members, loans, installments, payments = dataset
    started = perf_counter()

    def measured(label, operation, *args):
        if detail_metrics is None:
            return operation(*args)
        began = perf_counter()
        result = operation(*args)
        detail_metrics[label] = perf_counter() - began
        return result

    with conn.transaction():
        isolation, role = conn.execute("""
            SELECT current_setting('transaction_isolation'),
                   current_setting('session_replication_role')
        """).fetchone()
        if isolation != "read committed" or role != "origin":
            raise RuntimeError("Bulk load requires READ COMMITTED and origin replication role")

        conn.execute("LOCK TABLE " + ", ".join("public." + t for t in TABLES) +
                     " IN ACCESS EXCLUSIVE MODE")
        for table in TABLES:
            if conn.execute("SELECT EXISTS (SELECT 1 FROM public." + table + ")").fetchone()[0]:
                raise RuntimeError("Database must be empty; refusing to overwrite existing records")
        _check_trigger_state(conn)
        _set_financial_triggers(conn, False)
        if detail_metrics is not None:
            detail_metrics['setup_seconds'] = perf_counter() - started

        bids = measured("reserve_branches_seconds", _reserve_ids, conn, "branches", "branch_id", len(branches))
        mids = measured("reserve_members_seconds", _reserve_ids, conn, "members", "member_id", len(members))
        pids = measured("reserve_credit_products_seconds", _reserve_ids, conn, "credit_products", "product_id", len(PRODUCTS))
        lids = measured("reserve_loans_seconds", _reserve_ids, conn, "loans", "loan_id", len(loans))
        iids = measured("reserve_installments_seconds", _reserve_ids, conn, "installments", "installment_id", len(installments))
        payids = measured("reserve_payments_seconds", _reserve_ids, conn, "payments", "payment_id", len(payments))

        measured("copy_branches_seconds", _copy_rows, conn, "branches", "branch_id,branch_code,name,city,state",
                   ((key, *row) for key, row in zip(bids, branches)))
        measured("copy_members_seconds", _copy_rows, conn, "members", "member_id,current_branch_id,segment,joined_at",
                   ((key, bids[b], s, d) for key, (b, s, d) in zip(mids, members)))
        measured("copy_credit_products_seconds", _copy_rows, conn, "credit_products", "product_id,name,description",
                   ((key, name, "Synthetic credit product") for key, name in zip(pids, PRODUCTS)))
        measured("copy_loans_seconds", _copy_rows, conn, "loans",
                   "loan_id,member_id,product_id,originating_branch_id,principal_amount,"
                   "monthly_interest_rate,term_months,amortization_system,contracted_at",
                   ((key, mids[m], pids[p], bids[b], *rest)
                    for key, (m, p, b, *rest) in zip(lids, loans)))
        measured("copy_installments_seconds", _copy_rows, conn, "installments",
                   "installment_id,loan_id,installment_number,due_date,principal_amount,interest_amount",
                   ((key, lids[l], *rest) for key, (l, *rest) in zip(iids, installments)))
        measured("copy_payments_seconds", _copy_rows, conn, "payments", "payment_id,member_id,paid_at,amount",
                   ((key, mids[m], paid, sum(a for _, a in allocations))
                    for key, (m, paid, allocations) in zip(payids, payments)))
        measured("copy_payment_allocations_seconds", _copy_rows, conn, "payment_allocations", "payment_id,installment_id,amount",
                   ((key, iids[i], amount)
                    for key, (_, _, allocations) in zip(payids, payments)
                    for i, amount in allocations))
        # Also force any native deferred constraints before the custom audit.
        measured("force_constraints_seconds", conn.execute, "SET CONSTRAINTS ALL IMMEDIATE")
        inserted = perf_counter()
        conn.execute("ANALYZE " + ", ".join("public." + t for t in TABLES))
        analyzed = perf_counter()
        validate_bulk(conn)
        validated = perf_counter()
        _set_financial_triggers(conn, True)
        restored = perf_counter()
        if metrics is not None:
            metrics.update(insertion_seconds=inserted - started,
                           analyze_seconds=analyzed - inserted,
                           deferred_validation_seconds=validated - analyzed,
                           trigger_restore_seconds=restored - validated,
                           analyze_plus_validation_seconds=validated - inserted,
                           insertion_plus_analyze_plus_validation_seconds=validated - started)
        # Match the original loader's constraint mode at its return boundary.
    count = sum(len(allocations) for _, _, allocations in payments)
    return dict(zip(TABLES, (len(bids), len(mids), len(pids), len(lids),
                             len(iids), len(payids), count)))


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
