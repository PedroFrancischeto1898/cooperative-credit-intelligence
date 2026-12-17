-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 03 | Q-01 validation (test)
-- PURPOSE: Validate snapshot grain, balances and temporal boundaries.
-- REQUIRES: 01, 02 and 03.
-- ============================================================================

-- Q-01: run after 01_schema, 02_integrity and 03_installment_snapshot.
-- The fixture is rolled back; identity sequences may advance.
BEGIN ISOLATION LEVEL READ COMMITTED;
SET CONSTRAINTS ALL DEFERRED;

DO $test$
DECLARE
    b bigint;
    m bigint;
    c bigint;
    l bigint;
    future_l bigint;
    i1 bigint;
    i2 bigint;
    i3 bigint;
    p bigint;
    e record;
    actual record;
    ref date := DATE '2026-12-01';
    prefix text := 'SNAP_' || txid_current()::text;
    n bigint;
BEGIN
    -- Reconcile the existing dataset before inserting a fixture.
    IF (SELECT count(*) FROM public.installment_snapshot(ref)) <>
       (SELECT count(*) FROM public.installments i JOIN public.loans l0
        ON l0.loan_id=i.loan_id WHERE l0.contracted_at<=ref)
       OR EXISTS (
           SELECT installment_id FROM public.installment_snapshot(ref)
           GROUP BY installment_id HAVING count(*)<>1
       )
       OR (SELECT coalesce(sum(paid_amount),0) FROM public.installment_snapshot(ref))
          <> (SELECT coalesce(sum(amount),0) FROM public.payments WHERE paid_at<=ref)
    THEN RAISE EXCEPTION 'FAIL 01 - Dataset count or payment reconciliation'; END IF;
    RAISE NOTICE 'PASS 01 - Dataset grain and total payments reconciled';

    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES (prefix,'Snapshot test','Bauru','SP') RETURNING branch_id INTO b;
    INSERT INTO public.members(current_branch_id,segment,joined_at)
        VALUES (b,'PF',DATE '2025-01-01') RETURNING member_id INTO m;
    INSERT INTO public.credit_products(name,description)
        VALUES (prefix,'Snapshot test') RETURNING product_id INTO c;
    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES (m,c,b,1500,0.02,3,'SAC',DATE '2026-01-01') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES (l,1,DATE '2026-02-01',500,30) RETURNING installment_id INTO i1;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES (l,2,DATE '2026-03-01',500,20) RETURNING installment_id INTO i2;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES (l,3,DATE '2026-04-01',500,10) RETURNING installment_id INTO i3;

    INSERT INTO public.payments(member_id,paid_at,amount)
        VALUES (m,DATE '2026-02-05',600) RETURNING payment_id INTO p;
    INSERT INTO public.payment_allocations(payment_id,installment_id,amount)
        VALUES (p,i1,500),(p,i2,100);
    INSERT INTO public.payments(member_id,paid_at,amount)
        VALUES (m,DATE '2026-02-10',30) RETURNING payment_id INTO p;
    INSERT INTO public.payment_allocations(payment_id,installment_id,amount)
        VALUES (p,i1,30);
    INSERT INTO public.payments(member_id,paid_at,amount)
        VALUES (m,DATE '2026-03-01',200) RETURNING payment_id INTO p;
    INSERT INTO public.payment_allocations(payment_id,installment_id,amount)
        VALUES (p,i2,200);
    INSERT INTO public.payments(member_id,paid_at,amount)
        VALUES (m,DATE '2026-03-10',220) RETURNING payment_id INTO p;
    INSERT INTO public.payment_allocations(payment_id,installment_id,amount)
        VALUES (p,i2,220);

    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES (m,c,b,100,0,1,'SAC',DATE '2026-03-02') RETURNING loan_id INTO future_l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES (future_l,1,DATE '2026-04-02',100,0);
    SET CONSTRAINTS ALL IMMEDIATE;

    -- Each row is an independently specified expected result.
    FOR e IN SELECT * FROM (VALUES
        (DATE '2026-02-01',i1,  0,530, 0,  0,0,'DUE_TODAY'),
        (DATE '2026-02-05',i1,500, 30,30,530,4,'OVERDUE'),
        (DATE '2026-02-05',i2,100,420, 0,  0,0,'NOT_DUE'),
        (DATE '2026-02-05',i3,  0,510, 0,  0,0,'NOT_DUE'),
        (DATE '2026-02-10',i1,530,  0, 0,530,0,'PAID'),
        (DATE '2026-03-01',i2,300,220, 0,  0,0,'DUE_TODAY'),
        (DATE '2026-03-10',i2,520,  0, 0,520,0,'PAID'),
        (DATE '2026-04-02',i3,  0,510,510,510,1,'OVERDUE')
    ) AS v(d,id,paid,balance,overdue,matured,days,status)
    LOOP
        SELECT * INTO STRICT actual FROM public.installment_snapshot(e.d) s
        WHERE s.installment_id=e.id;
        IF ROW(actual.paid_amount,actual.outstanding_amount,actual.overdue_amount,
               actual.matured_amount,actual.days_overdue,actual.payment_status)
           IS DISTINCT FROM ROW(e.paid::numeric,e.balance::numeric,e.overdue::numeric,
               e.matured::numeric,e.days,e.status)
           OR actual.reference_date IS DISTINCT FROM e.d
           OR actual.member_id IS DISTINCT FROM m
           OR actual.branch_id IS DISTINCT FROM b
           OR actual.product_id IS DISTINCT FROM c
           OR actual.installment_amount IS DISTINCT FROM
              actual.principal_amount+actual.interest_amount
        THEN RAISE EXCEPTION 'FAIL - Snapshot mismatch on % installment %', e.d,e.id;
        END IF;
        RAISE NOTICE 'PASS - %: installment %, %',e.d,e.id,e.status;
    END LOOP;

    IF EXISTS (SELECT 1 FROM public.installment_snapshot(DATE '2025-12-31') s WHERE s.loan_id=l)
       OR EXISTS (SELECT 1 FROM public.installment_snapshot(DATE '2026-03-01') s WHERE s.loan_id=future_l)
       OR (SELECT count(*) FROM public.installment_snapshot(DATE '2026-03-01') s WHERE s.loan_id=l)<>3
       OR (SELECT count(*) FROM public.installment_snapshot(DATE '2026-03-02') s WHERE s.loan_id=future_l)<>1
    THEN RAISE EXCEPTION 'FAIL - Contract date boundary'; END IF;
    RAISE NOTICE 'PASS - Contract date boundary';
    RAISE NOTICE 'SUCCESS: 10 snapshot checks passed. Rolling back fixture.';
END;
$test$;
ROLLBACK;
