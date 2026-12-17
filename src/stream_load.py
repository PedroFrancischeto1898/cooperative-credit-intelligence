"""Bounded-memory initial portfolio pipeline (experimental PERF-02).

The original generate/load/audit implementations remain as independent references.
One transaction; each batch uses local logical indices and the original RNG stream.
"""
from collections import defaultdict
from contextlib import ExitStack
from datetime import date, timedelta
from decimal import Decimal
from random import Random
from time import perf_counter

from src.amortization import schedule, money
from src.generate_data import (
    REFERENCE_DATE, PRODUCTS, TABLES, add_months, _check_trigger_state,
    _set_financial_triggers, _reserve_ids, _copy_rows,
)
from src.validation_variants import validate, variant


def catalog_branches():
    branches = tuple((f"B{i:02}", f"Synthetic branch {i}", city, "SP")
                     for i, city in enumerate(("Bauru", "Marilia", "Lins", "Botucatu"), 1))
    return branches


def iter_batches(seed, member_count, batch_size):
    """Yield datasets with local IDs, preserving original logical ordering."""
    if member_count < 1 or batch_size < 1:
        raise ValueError("member_count and batch_size must be positive")
    rng = Random(seed)
    branches = catalog_branches()
    for start in range(0, member_count, batch_size):
        members, loans, installments, payments = [], [], [], []
        for member in range(min(batch_size, member_count - start)):
            events = defaultdict(list)
            branch = (start + member) % len(branches)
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
                            events[paid].append((index, amount))

            payments.extend((member, paid, tuple(allocations))
                            for paid, allocations in sorted(events.items()))
        yield tuple(members), tuple(loans), tuple(installments), tuple(payments)
        del members, loans, installments, payments, events


# All identifiers and column lists are fixed source constants.
COLUMNS = {
    "branches": "branch_id,branch_code,name,city,state",
    "credit_products": "product_id,name,description",
    "members": "member_id,current_branch_id,segment,joined_at",
    "loans": "loan_id,member_id,product_id,originating_branch_id,principal_amount,"
             "monthly_interest_rate,term_months,amortization_system,contracted_at",
    "installments": "installment_id,loan_id,installment_number,due_date,principal_amount,interest_amount",
    "payments": "payment_id,member_id,paid_at,amount",
    "payment_allocations": "payment_id,installment_id,amount",
}


def business_rows(batch, bids, pids, mids, lids, iids, payids):
    members, loans, installments, payments = batch
    return {
        "members": ((key, bids[b], s, d) for key, (b, s, d) in zip(mids, members)),
        "loans": ((key, mids[m], pids[p], bids[b], *rest)
                  for key, (m, p, b, *rest) in zip(lids, loans)),
        "installments": ((key, lids[l], *rest)
                         for key, (l, *rest) in zip(iids, installments)),
        "payments": ((key, mids[m], paid, sum(a for _, a in allocations))
                     for key, (m, paid, allocations) in zip(payids, payments)),
        "payment_allocations": ((key, iids[i], amount)
                                for key, (_, _, allocations) in zip(payids, payments)
                                for i, amount in sorted(allocations)),
    }


def load_stream(conn, seed, members, batch_size=1000, *, metrics=None, validator="combined"):
    return _load_batches(conn, iter_batches(seed, members, batch_size),
                         metrics=metrics, validator=validator)


def _load_batches(conn, batches, *, metrics=None, validator="combined"):
    """Consume batches atomically; injectable iterable for rollback tests."""
    variant(validator)  # Reject unknown variants before any database work.
    times = {}
    counts = dict.fromkeys(TABLES, 0)
    started = perf_counter()

    def measured(label, operation, *args):
        before = perf_counter()
        result = operation(*args)
        times[label] = times.get(label, 0.0) + perf_counter() - before
        return result

    def reserve(table, count):
        return measured(f"reserve_{table}_seconds", _reserve_ids, conn, table,
                        COLUMNS[table].split(",")[0], count)

    def copy(table, rows):
        measured(f"copy_{table}_seconds", _copy_rows, conn, table, COLUMNS[table], rows)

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
        times["setup_seconds"] = perf_counter() - started
        branches = catalog_branches()
        bids = reserve("branches", len(branches))
        pids = reserve("credit_products", len(PRODUCTS))
        copy("branches", ((key, *row) for key, row in zip(bids, branches)))
        copy("credit_products", ((key, name, "Synthetic credit product")
                                 for key, name in zip(pids, PRODUCTS)))
        counts["branches"], counts["credit_products"] = len(bids), len(pids)

        # Explicit next()/del keeps the previous batch from overlapping the next
        # at generation time. Only fixed-size counters and catalog IDs persist.
        iterator = iter(batches)
        batch_count = 0
        while True:
            began = perf_counter()
            try:
                batch = next(iterator)
            except StopIteration:
                times["generation_seconds"] = times.get("generation_seconds", 0) + perf_counter() - began
                break
            times["generation_seconds"] = times.get("generation_seconds", 0) + perf_counter() - began
            batch_count += 1
            members, loans, installments, payments = batch
            mids = reserve("members", len(members))
            lids = reserve("loans", len(loans))
            iids = reserve("installments", len(installments))
            payids = reserve("payments", len(payments))
            rows = business_rows(batch, bids, pids, mids, lids, iids, payids)
            for table, records in rows.items():
                copy(table, records)
            for table, size in zip(("members", "loans", "installments", "payments", "payment_allocations"),
                                   (len(mids), len(lids), len(iids), len(payids),
                                    sum(len(a) for _, _, a in payments))):
                counts[table] += size
            del rows, records, batch, members, loans, installments, payments, mids, lids, iids, payids

        measured("force_constraints_seconds", conn.execute, "SET CONSTRAINTS ALL IMMEDIATE")
        inserted = perf_counter()
        measured("analyze_seconds", conn.execute, "ANALYZE " + ", ".join("public." + t for t in TABLES))
        measured("validation_seconds", validate, conn, validator)
        measured("trigger_restore_seconds", _set_financial_triggers, conn, True)
    if metrics is not None:
        metrics.update(times)
        metrics["batch_count"] = batch_count
        metrics["generation_plus_insertion_seconds"] = inserted - started
        metrics["generation_load_through_commit_seconds"] = perf_counter() - started
    return counts


def _take(cursor, size, table):
    """Read only one expected batch, failing on truncated data."""
    rows = cursor.fetchmany(size) if size else []
    if len(rows) != size:
        raise AssertionError(f"Missing rows in {table}: expected {size}, got {len(rows)}")
    return rows


def _compare(table, actual, expected):
    from itertools import zip_longest
    missing = object()
    for found, wanted in zip_longest(actual, expected, fillvalue=missing):
        if found != wanted:
            raise AssertionError(f"{table} differs: {found!r} != {wanted!r}")


def audit_stream(conn, seed, members, batch_size=1000, *, indicators=False):
    """Full comparison in a consistent read-only snapshot, without global maps.

    Caller owns the transaction. Ordered server cursors stream physical IDs
    (gaps are fine); batch-local maps reconstruct all expected foreign keys.
    Optionally compute independent branch indicators from the same batches.
    """
    counts = dict.fromkeys(TABLES, 0)
    totals = [[0, 0, *([Decimal("0")] * 6)] for _ in catalog_branches()]
    with ExitStack() as stack:
        cursors = {}
        for table in TABLES:
            cur = stack.enter_context(conn.cursor(name=f"audit_stream_{table}"))
            order = ("payment_id,installment_id" if table == "payment_allocations"
                     else COLUMNS[table].split(",")[0])
            cur.execute(f"SELECT {COLUMNS[table]} FROM public.{table} ORDER BY {order}")
            cursors[table] = cur
        branches = catalog_branches()
        actual = _take(cursors["branches"], len(branches), "branches")
        bids = [r[0] for r in actual]
        _compare("branches", actual, ((key, *r) for key, r in zip(bids, branches)))
        actual = _take(cursors["credit_products"], len(PRODUCTS), "credit_products")
        pids = [r[0] for r in actual]
        _compare("credit_products", actual, ((key, name, "Synthetic credit product")
                                             for key, name in zip(pids, PRODUCTS)))
        counts["branches"], counts["credit_products"] = len(bids), len(pids)
        for batch in iter_batches(seed, members, batch_size):
            member_rows, loans, installments, payments = batch
            actual = {}
            for table, size in zip(("members", "loans", "installments", "payments"),
                                   map(len, batch)):
                actual[table] = _take(cursors[table], size, table)
            ids = [[r[0] for r in actual[t]] for t in ("members", "loans", "installments", "payments")]
            expected = business_rows(batch, bids, pids, *ids)
            actual["payment_allocations"] = _take(cursors["payment_allocations"],
                                                  sum(len(a) for _, _, a in payments),
                                                  "payment_allocations")
            for table, rows in expected.items():
                _compare(table, actual[table], rows)
                counts[table] += len(actual[table])
            if indicators:
                _accumulate_indicators(totals, batch)
            del actual, expected, rows, ids, batch, member_rows, loans, installments, payments
        for table, cur in cursors.items():
            if cur.fetchone() is not None:
                raise AssertionError(f"Unexpected extra rows in {table}")
    if indicators:
        actual = conn.execute("""
            SELECT branch_code,loan_count,borrower_count,contracted_principal,
                   contracted_installment_amount,paid_amount,outstanding_amount,
                   matured_amount,overdue_amount,overdue_ratio
            FROM public.branch_indicators(%s) ORDER BY branch_code
        """, (REFERENCE_DATE,)).fetchall()
        _compare("branch totals", (r[:-1] for r in actual),
                 ((b[0], *t) for b, t in zip(branches, totals)))
        for row in actual:
            matured, overdue, ratio = row[-3:]
            if ((matured == 0 and ratio is not None) or
                (matured != 0 and (ratio is None or abs(ratio - overdue / matured) > Decimal("1e-15")))):
                raise AssertionError("Invalid branch overdue ratio")
        print("PASS - independent streaming branch indicators")
    for table, count in counts.items():
        print(f"PASS - {table}: {count} rows match (stream)")
    return counts


def _accumulate_indicators(totals, batch):
    """Borrowers never cross batch boundaries; counts are additive here."""
    _, loans, installments, payments = batch
    paid = defaultdict(lambda: Decimal("0"))
    for _, day, allocations in payments:
        if day <= REFERENCE_DATE:
            for index, amount in allocations:
                paid[index] += amount
    borrowers = set()
    for member, _, branch, *rest, contracted in loans:
        if contracted <= REFERENCE_DATE:
            totals[branch][0] += 1
            borrowers.add((branch, member))
    for branch, _ in borrowers:
        totals[branch][1] += 1
    for index, (loan, _, due, principal, interest) in enumerate(installments):
        _, _, branch, *rest, contracted = loans[loan]
        if contracted > REFERENCE_DATE:
            continue
        t = totals[branch]
        scheduled = principal + interest
        received = paid[index]
        outstanding = scheduled - received
        t[2] += principal
        t[3] += scheduled
        t[4] += received
        t[5] += outstanding
        if due < REFERENCE_DATE:
            t[6] += scheduled
            t[7] += outstanding
