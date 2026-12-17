-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 10 | Q-08 validation (test)
-- PURPOSE: Reconcile projected balances and historical receipts; test timing and prepayments.
-- REQUIRES: 03, 04 and 10.
-- ============================================================================

-- Script 10 / Q-08. Requires schema, integrity, Q-01 and script 10.
-- All fixture rows are rolled back; identity sequences may advance.
BEGIN ISOLATION LEVEL READ COMMITTED;
SET CONSTRAINTS ALL DEFERRED;
DO $test$
DECLARE
    ref date := DATE '2026-12-01';
    start_d date := DATE '2024-01-01';
    prefix text := 'CF_' || txid_current()::text;
    b bigint; b2 bigint; m bigint; c bigint; l bigint;
    i1 bigint; i2 bigint; i3 bigint; i4 bigint; i5 bigint; p bigint;
    e record; r record;
BEGIN
    IF EXISTS (
        SELECT 1 FROM public.contractual_receivables(ref) s
        WHERE s.scheduled_amount<>s.scheduled_principal+s.scheduled_interest
           OR s.scheduled_amount<>s.paid_amount+s.remaining_amount
           OR s.remaining_amount<0
           OR s.open_installment_count>s.installment_count
    ) OR EXISTS (
        SELECT branch_id,period_type,month_start FROM public.contractual_receivables(ref)
        GROUP BY branch_id,period_type,month_start HAVING count(*)<>1
    ) THEN RAISE EXCEPTION 'FAIL 01 - Projection grain or arithmetic'; END IF;
    RAISE NOTICE 'PASS 01 - Projection grain and arithmetic';

    IF EXISTS (
        SELECT 1 FROM public.branch_indicators(ref) b0
        WHERE b0.outstanding_amount IS DISTINCT FROM
              (SELECT sum(s.remaining_amount) FROM public.contractual_receivables(ref) s
               WHERE s.branch_id=b0.branch_id)
           OR b0.overdue_amount IS DISTINCT FROM
              (SELECT s.remaining_amount FROM public.contractual_receivables(ref) s
               WHERE s.branch_id=b0.branch_id AND s.period_type='OVERDUE')
           OR b0.paid_amount IS DISTINCT FROM
              (SELECT sum(s.paid_amount) FROM public.contractual_receivables(ref) s
               WHERE s.branch_id=b0.branch_id)
    ) THEN RAISE EXCEPTION 'FAIL 02 - Projection reconciliation'; END IF;
    RAISE NOTICE 'PASS 02 - Projection balances reconcile with Q-02';

    IF (SELECT count(*) FROM public.monthly_receipts(start_d,ref)) <>
       36*(SELECT count(*) FROM public.branches)
       OR (SELECT coalesce(sum(received_amount),0) FROM public.monthly_receipts(start_d,ref))
          <> (SELECT coalesce(sum(amount),0) FROM public.payments WHERE paid_at BETWEEN start_d AND ref)
       OR EXISTS (SELECT branch_id,month_start FROM public.monthly_receipts(start_d,ref)
                  GROUP BY branch_id,month_start HAVING count(*)<>1)
    THEN RAISE EXCEPTION 'FAIL 03 - Historical receipts reconciliation'; END IF;
    RAISE NOTICE 'PASS 03 - Historical receipts grain and payment total';

    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES(prefix||'_1','Cash fixture','Bauru','SP') RETURNING branch_id INTO b;
    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES(prefix||'_2','Cash fixture 2','Bauru','SP') RETURNING branch_id INTO b2;
    INSERT INTO public.members(current_branch_id,segment,joined_at)
        VALUES(b2,'PF',DATE '2025-01-01') RETURNING member_id INTO m;
    INSERT INTO public.credit_products(name,description)
        VALUES(prefix,'Cash fixture') RETURNING product_id INTO c;

    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES(m,c,b,400,0.02,4,'SAC',DATE '2026-10-01') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,1,DATE '2026-11-01',100,8) RETURNING installment_id INTO i1;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,2,ref,100,6) RETURNING installment_id INTO i2;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,3,DATE '2027-01-01',100,4) RETURNING installment_id INTO i3;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,4,DATE '2027-02-01',100,2) RETURNING installment_id INTO i4;

    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES(m,c,b2,100,0,1,'SAC',DATE '2026-11-15') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,1,DATE '2026-12-15',100,0) RETURNING installment_id INTO i5;
    -- A distributed payment: two future installments in distinct origin branches.
    INSERT INTO public.payments(member_id,paid_at,amount)
        VALUES(m,DATE '2026-11-20',70) RETURNING payment_id INTO p;
    INSERT INTO public.payment_allocations(payment_id,installment_id,amount)
        VALUES(p,i3,40),(p,i5,30);
    -- Inclusive payment on reference date, fully pays the due-today installment.
    INSERT INTO public.payments(member_id,paid_at,amount)
        VALUES(m,ref,106) RETURNING payment_id INTO p;
    INSERT INTO public.payment_allocations(payment_id,installment_id,amount) VALUES(p,i2,106);
    -- After reference date: must not affect either result at ref.
    INSERT INTO public.payments(member_id,paid_at,amount)
        VALUES(m,DATE '2026-12-02',108) RETURNING payment_id INTO p;
    INSERT INTO public.payment_allocations(payment_id,installment_id,amount) VALUES(p,i1,108);
    -- Future loan excluded completely.
    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES(m,c,b,999,0,1,'SAC',DATE '2026-12-02') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,1,DATE '2027-01-02',999,0);
    SET CONSTRAINTS ALL IMMEDIATE;

    FOR e IN SELECT * FROM (VALUES
        (b,'OVERDUE',NULL::date,1,1,108,0,108),
        (b,'DUE_TODAY',NULL::date,1,0,106,106,0),
        (b,'FUTURE',DATE '2026-12-01',0,0,0,0,0),
        (b,'FUTURE',DATE '2027-01-01',1,1,104,40,64),
        (b,'FUTURE',DATE '2027-02-01',1,1,102,0,102),
        (b2,'FUTURE',DATE '2026-12-01',1,1,100,30,70)
    ) AS v(branch,bucket,mo,n,open_n,scheduled,paid,remaining) LOOP
        SELECT * INTO STRICT r FROM public.contractual_receivables(ref) s
        WHERE s.branch_id=e.branch AND s.period_type=e.bucket
          AND s.month_start IS NOT DISTINCT FROM e.mo;
        IF ROW(r.installment_count,r.open_installment_count,r.scheduled_amount,
               r.paid_amount,r.remaining_amount) IS DISTINCT FROM
           ROW(e.n::bigint,e.open_n::bigint,e.scheduled::numeric,e.paid::numeric,e.remaining::numeric)
        THEN RAISE EXCEPTION 'FAIL 04 - Projection fixture %, %',e.bucket,e.mo; END IF;
    END LOOP;
    RAISE NOTICE 'PASS 04 - Overdue, due today, future, prepayment and future loan exclusion';

    FOR e IN SELECT * FROM (VALUES
        (b,DATE '2026-10-01',0,true),(b,DATE '2026-11-01',40,true),
        (b,DATE '2026-12-01',106,false),(b2,DATE '2026-11-01',30,true),
        (b2,DATE '2026-12-01',0,false)
    ) AS v(branch,mo,amount,complete) LOOP
        SELECT * INTO STRICT r FROM public.monthly_receipts(DATE '2026-10-01',ref) s
        WHERE s.branch_id=e.branch AND s.month_start=e.mo;
        IF ROW(r.received_amount,r.is_complete_month) IS DISTINCT FROM
           ROW(e.amount::numeric,e.complete)
        THEN RAISE EXCEPTION 'FAIL 05 - Receipts fixture %',e.mo; END IF;
    END LOOP;
    RAISE NOTICE 'PASS 05 - Actual payment date, split across origin branches and partial month';

    IF EXISTS (SELECT 1 FROM public.monthly_receipts(ref+1,ref))
       OR (SELECT count(*) FROM public.contractual_receivables(DATE '2024-01-01') s
           WHERE s.branch_id=b AND s.period_type='FUTURE' AND s.remaining_amount<>0)<>0
    THEN RAISE EXCEPTION 'FAIL 06 - Empty or inverted interval'; END IF;
    RAISE NOTICE 'PASS 06 - Empty eligible portfolio and inverted receipt interval';
    RAISE NOTICE 'SUCCESS: 6 contractual receivables checks passed. Rolling back fixture.';
END;
$test$;
ROLLBACK;
