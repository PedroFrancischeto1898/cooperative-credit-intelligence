"""Read-only reproducibility audit of the original synthetic portfolio.

Run from repository root: python -m src.audit_data --seed 42 --members 100
Compare every business field and relationship with a fresh generation.
Map logical indices to the ordered identities created by the original loader:
identity gaps/offsets are allowed, but the original insertion order is assumed.
No credentials, writes, new database or reload are required.
"""
import argparse
from collections import defaultdict
from decimal import Decimal
from getpass import getpass

import psycopg

from src.generate_data import PRODUCTS, REFERENCE_DATE, generate

ZERO = Decimal("0")


def verify(label, actual, expected):
    if len(actual) != len(expected):
        raise AssertionError(
            f"{label}: expected {len(expected)} rows, found {len(actual)}"
        )
    for index, (found, wanted) in enumerate(zip(actual, expected), 1):
        if found != wanted:
            raise AssertionError(
                f"{label}: row {index} differs; expected {wanted!r}, found {found!r}"
            )
    print(f"PASS - {label}: {len(expected)} rows match")


def verify_table(conn, label, query, expected):
    rows = conn.execute(query).fetchall()
    verify(label, [r[1:] for r in rows], list(expected))
    return [r[0] for r in rows]


def audit_tables(conn, dataset):
    branches, members, loans, installments, payments = dataset
    bids = verify_table(conn, "branches",
        "SELECT branch_id,branch_code,name,city,state FROM public.branches ORDER BY branch_id",
        branches)
    mids = verify_table(conn, "members",
        "SELECT member_id,current_branch_id,segment,joined_at FROM public.members ORDER BY member_id",
        ((bids[b], s, d) for b, s, d in members))
    pids = verify_table(conn, "credit_products",
        "SELECT product_id,name,description FROM public.credit_products ORDER BY product_id",
        ((p, "Synthetic credit product") for p in PRODUCTS))
    lids = verify_table(conn, "loans",
        "SELECT loan_id,member_id,product_id,originating_branch_id,principal_amount,"
        "monthly_interest_rate,term_months,amortization_system,contracted_at "
        "FROM public.loans ORDER BY loan_id",
        ((mids[m], pids[p], bids[b], *rest) for m, p, b, *rest in loans))
    iids = verify_table(conn, "installments",
        "SELECT installment_id,loan_id,installment_number,due_date,principal_amount,"
        "interest_amount FROM public.installments ORDER BY installment_id",
        ((lids[l], *rest) for l, *rest in installments))
    payids = verify_table(conn, "payments",
        "SELECT payment_id,member_id,paid_at,amount FROM public.payments ORDER BY payment_id",
        ((mids[m], paid, sum((a for _, a in allocations), ZERO))
         for m, paid, allocations in payments))
    expected_allocations = sorted(
        (payids[j], iids[i], amount)
        for j, (_, _, allocations) in enumerate(payments)
        for i, amount in allocations
    )
    verify("payment_allocations", conn.execute(
        "SELECT payment_id,installment_id,amount FROM public.payment_allocations "
        "ORDER BY payment_id,installment_id"
    ).fetchall(), expected_allocations)


def audit_branch_indicators(conn, dataset):
    """Independent Python aggregation; do not use SQL snapshot for expected totals."""
    branches, _, loans, installments, payments = dataset
    paid_by_installment = defaultdict(lambda: ZERO)
    for _, paid, allocations in payments:
        if paid <= REFERENCE_DATE:
            for idx, amount in allocations:
                paid_by_installment[idx] += amount

    # Loan count and distinct borrowers, followed by six monetary indicators:
    # principal, scheduled amount, paid, outstanding, matured, overdue.
    totals = [[0, set(), ZERO, ZERO, ZERO, ZERO, ZERO, ZERO]
              for _ in branches]
    for member, _, branch, _, _, _, _, contracted in loans:
        if contracted <= REFERENCE_DATE:
            totals[branch][0] += 1
            totals[branch][1].add(member)
    for idx, (loan, _, due, principal, interest) in enumerate(installments):
        _, _, branch, _, _, _, _, contracted = loans[loan]
        if contracted > REFERENCE_DATE:
            continue
        scheduled = principal + interest
        paid = paid_by_installment[idx]
        outstanding = scheduled - paid
        t = totals[branch]
        t[2] += principal
        t[3] += scheduled
        t[4] += paid
        t[5] += outstanding
        if due < REFERENCE_DATE:
            t[6] += scheduled
            t[7] += outstanding

    expected = sorted(
        (b[0], t[0], len(t[1]), *t[2:])
        for b, t in zip(branches, totals)
    )
    actual = conn.execute(
        "SELECT branch_code,loan_count,borrower_count,contracted_principal,"
        "contracted_installment_amount,paid_amount,outstanding_amount,"
        "matured_amount,overdue_amount,overdue_ratio "
        "FROM public.branch_indicators(%s) ORDER BY branch_code",
        (REFERENCE_DATE,),
    ).fetchall()
    verify("independent branch totals", [r[:-1] for r in actual], expected)
    for r in actual:
        matured, overdue, ratio = r[-3:]
        if matured == 0:
            if ratio is not None:
                raise AssertionError(f"{r[0]}: expected NULL overdue ratio")
        elif ratio is None or abs(ratio - overdue / matured) > Decimal("1e-15"):
            raise AssertionError(f"{r[0]}: overdue ratio differs")
    print("PASS - independent branch overdue ratios")
    print("Portfolio totals (BRL):")
    for column, label in enumerate(
        ("principal", "scheduled", "paid", "outstanding", "matured", "overdue"), 2
    ):
        print(f"  {label}: {sum((r[column + 1] for r in expected), ZERO):.2f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="cooperative_credit",
                        help="Existing project database (default: cooperative_credit)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--members", type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.members <= 10000:
        parser.error("--members must be between 1 and 10000")
    expected = generate(args.seed, args.members)
    if expected != generate(args.seed, args.members):
        raise AssertionError("Repeated generation with identical parameters differs")
    print("PASS - repeated generation with identical parameters")

    host = input("PostgreSQL host [localhost]: ").strip() or "localhost"
    port = input("Port [5432]: ").strip() or "5432"
    user = input("User [postgres]: ").strip() or "postgres"
    password = getpass("PostgreSQL password: ")
    with psycopg.connect(host=host, port=port, user=user, password=password,
                         dbname=args.database, connect_timeout=5) as conn:
        # One consistent read snapshot; PostgreSQL rejects writes in this transaction.
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        audit_tables(conn, expected)
        audit_branch_indicators(conn, expected)

    print(f"SUCCESS: seed={args.seed}; members={args.members}; reference_date={REFERENCE_DATE}")
    print("All seven tables and independent branch indicators match. No data modified.")


if __name__ == "__main__":
    main()
