-- Full financial audit for the exclusive initial load.
-- Requires the native constraints of 01_schema.sql; no COMMIT or trigger changes.
-- Mirrors the invariants in 02_integrity.sql, without recomputing SAC/Price.
DO $bulk$
DECLARE
    bad bigint;
BEGIN
    SELECT l.loan_id INTO bad
    FROM public.loans l
    LEFT JOIN public.installments i USING (loan_id)
    GROUP BY l.loan_id, l.term_months, l.principal_amount
    HAVING count(i.installment_id) <> l.term_months
       OR coalesce(sum(i.principal_amount), 0) <> l.principal_amount
       OR min(i.installment_number) IS DISTINCT FROM 1
       OR max(i.installment_number) IS DISTINCT FROM l.term_months
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Invalid schedule for loan %', bad USING ERRCODE = '23514';
    END IF;

    SELECT i.loan_id INTO bad
    FROM public.installments i JOIN public.loans l USING (loan_id)
    WHERE i.due_date < l.contracted_at
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Due date before contract for loan %', bad USING ERRCODE = '23514';
    END IF;

    SELECT p.payment_id INTO bad
    FROM public.payments p
    LEFT JOIN public.payment_allocations a USING (payment_id)
    GROUP BY p.payment_id, p.amount
    HAVING coalesce(sum(a.amount), 0) <> p.amount
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Allocation total differs from payment %', bad USING ERRCODE = '23514';
    END IF;

    SELECT a.installment_id INTO bad
    FROM public.payment_allocations a
    JOIN public.installments i USING (installment_id)
    GROUP BY a.installment_id, i.principal_amount, i.interest_amount
    HAVING sum(a.amount) > i.principal_amount + i.interest_amount
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Overpayment of installment %', bad USING ERRCODE = '23514';
    END IF;

    SELECT p.payment_id INTO bad
    FROM public.payment_allocations a
    JOIN public.payments p USING (payment_id)
    JOIN public.installments i USING (installment_id)
    JOIN public.loans l USING (loan_id)
    WHERE p.member_id <> l.member_id OR p.paid_at < l.contracted_at
    LIMIT 1;
    IF FOUND THEN
        RAISE EXCEPTION 'Payment % has incompatible borrower/date', bad USING ERRCODE = '23514';
    END IF;
END;
$bulk$;
