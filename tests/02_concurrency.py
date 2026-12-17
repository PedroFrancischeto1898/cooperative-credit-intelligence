"""Run against the local project database; test records are cleaned up."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from getpass import getpass
from time import monotonic, sleep
from uuid import uuid4

import psycopg
from psycopg.errors import CheckViolation


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', required=True,
                        help='Explicitly select an isolated project test database')
    args = parser.parse_args()
    if args.database == 'cooperative_credit':
        parser.error('Use an isolated test database, not the main portfolio')
    config = dict(
        host=input("PostgreSQL host [localhost]: ").strip() or "localhost",
        port=input("Port [5432]: ").strip() or "5432",
        dbname=args.database,
        user=input("User [postgres]: ").strip() or "postgres",
        password=getpass("PostgreSQL password: "),
        connect_timeout=5,
    )
    tag = "RACE_" + uuid4().hex[:12]

    def connect():
        return psycopg.connect(**config, options="-c default_transaction_isolation=read\\ committed -c statement_timeout=20000")

    def new_payment(conn, member, installment):
        p = conn.execute(
            "INSERT INTO public.payments(member_id,paid_at,amount) "
            "VALUES (%s, DATE '2026-02-02',400) RETURNING payment_id",
            (member,),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO public.payment_allocations(payment_id,installment_id,amount) VALUES (%s,%s,400)",
            (p, installment),
        )
        return p

    with connect() as setup:
        b = setup.execute(
            "INSERT INTO public.branches(branch_code,name,city,state) VALUES (%s,%s,'Bauru','SP') RETURNING branch_id",
            (tag, tag),
        ).fetchone()[0]
        m = setup.execute(
            "INSERT INTO public.members(current_branch_id,segment,joined_at) VALUES (%s,'PF',DATE '2025-01-01') RETURNING member_id",
            (b,),
        ).fetchone()[0]
        c = setup.execute(
            "INSERT INTO public.credit_products(name,description) VALUES (%s,'Concurrency fixture') RETURNING product_id",
            (tag,),
        ).fetchone()[0]
        l = setup.execute(
            "INSERT INTO public.loans(member_id,product_id,originating_branch_id,principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at) "
            "VALUES (%s,%s,%s,500,0,1,'SAC',DATE '2026-01-01') RETURNING loan_id",
            (m,c,b),
        ).fetchone()[0]
        i = setup.execute(
            "INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount) "
            "VALUES (%s,1,DATE '2026-02-01',500,0) RETURNING installment_id",
            (l,),
        ).fetchone()[0]

    try:
        with connect() as a, connect() as b_conn, connect() as observer:
            observer.autocommit = True
            pid_a = a.info.backend_pid
            pid_b = b_conn.info.backend_pid
            new_payment(a,m,i)

            def contender():
                try:
                    new_payment(b_conn,m,i)
                    b_conn.commit()
                    return "committed"
                except CheckViolation as exc:
                    b_conn.rollback()
                    if "Overpayment of installment" not in str(exc):
                        raise
                    return "rejected"

            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(contender)
                try:
                    deadline = monotonic() + 8
                    while monotonic() < deadline:
                        blockers = observer.execute(
                            "SELECT pg_blocking_pids(%s)", (pid_b,)
                        ).fetchone()[0]
                        if pid_a in blockers:
                            break
                        if future.done():
                            raise AssertionError("Contender finished before observed blocking")
                        sleep(0.05)
                    else:
                        raise AssertionError("Did not observe expected row-lock wait")
                    print("PASS 01 - Concurrent write blocked by first transaction")
                    a.commit()
                    if future.result(timeout=15) != "rejected":
                        raise AssertionError("Second payment should have been rejected")
                    print("PASS 02 - Excess concurrent payment rejected at commit")
                finally:
                    a.rollback()

            count, amount = observer.execute(
                "SELECT count(*),coalesce(sum(amount),0) FROM public.payments WHERE member_id=%s",
                (m,),
            ).fetchone()
            allocated = observer.execute(
                "SELECT coalesce(sum(amount),0) FROM public.payment_allocations WHERE installment_id=%s",
                (i,),
            ).fetchone()[0]
            if (count,amount,allocated) != (1,Decimal("400"),Decimal("400")):
                raise AssertionError("Unexpected persisted state after concurrent writes")
            print("PASS 03 - Only first payment persisted; failed transaction rolled back")
    finally:
        with connect() as cleanup:
            cleanup.execute("DELETE FROM public.payment_allocations WHERE installment_id=%s",(i,))
            cleanup.execute("DELETE FROM public.payments WHERE member_id=%s",(m,))
            cleanup.execute("DELETE FROM public.installments WHERE loan_id=%s",(l,))
            cleanup.execute("DELETE FROM public.loans WHERE loan_id=%s",(l,))
            cleanup.execute("DELETE FROM public.members WHERE member_id=%s",(m,))
            cleanup.execute("DELETE FROM public.credit_products WHERE product_id=%s",(c,))
            cleanup.execute("DELETE FROM public.branches WHERE branch_code=%s",(tag,))
    print("SUCCESS: 3 concurrency checks passed; fixture cleaned up.")


if __name__ == "__main__":
    main()
