-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 04 | Q-02 validation (test)
-- PURPOSE: Verify branch counts, financial totals, ratios and empty branches.
-- REQUIRES: 04 (and its prerequisites).
-- ============================================================================

-- Q-02: run after the schema, integrity and both analytical functions.
-- All test records are rolled back; identity sequences may advance.
BEGIN ISOLATION LEVEL READ COMMITTED;
SET CONSTRAINTS ALL DEFERRED;

DO $test$
DECLARE
    ref date := DATE '2026-12-01';
    fixture_ref date := DATE '2026-03-01';
    prefix text := 'BRANCH_' || txid_current()::text;
    b1 bigint; b2 bigint; b3 bigint; m bigint; c bigint;
    l bigint; i1 bigint; i2 bigint; p bigint;
    r record;
BEGIN
    IF (SELECT count(*) FROM public.branch_indicators(ref))
       <> (SELECT count(*) FROM public.branches)
       OR EXISTS (SELECT branch_id FROM public.branch_indicators(ref)
                  GROUP BY branch_id HAVING count(*)<>1)
    THEN RAISE EXCEPTION 'FAIL 01 - Branch grain'; END IF;
    RAISE NOTICE 'PASS 01 - One row per registered branch';

    IF EXISTS (
        SELECT 1 FROM public.branch_indicators(ref) s
        WHERE s.loan_count <> (SELECT count(*) FROM public.loans l0
             WHERE l0.originating_branch_id=s.branch_id AND l0.contracted_at<=ref)
        OR s.borrower_count <> (SELECT count(DISTINCT l0.member_id) FROM public.loans l0
             WHERE l0.originating_branch_id=s.branch_id AND l0.contracted_at<=ref)
        OR s.contracted_principal <> (SELECT coalesce(sum(l0.principal_amount),0)
             FROM public.loans l0 WHERE l0.originating_branch_id=s.branch_id AND l0.contracted_at<=ref)
    ) THEN RAISE EXCEPTION 'FAIL 02 - Reconciliation with loans'; END IF;
    RAISE NOTICE 'PASS 02 - Contract counts, borrowers and principal reconciled by branch';

    IF (SELECT coalesce(sum(paid_amount),0) FROM public.branch_indicators(ref))
       <> (SELECT coalesce(sum(amount),0) FROM public.payments WHERE paid_at<=ref)
       OR EXISTS (
           SELECT 1 FROM public.branch_indicators(ref) s
           WHERE s.contracted_installment_amount <> s.paid_amount+s.outstanding_amount
           OR s.overdue_amount < 0 OR s.overdue_amount > s.outstanding_amount
           OR s.overdue_amount > s.matured_amount
           OR s.overdue_ratio IS DISTINCT FROM
              s.overdue_amount/NULLIF(s.matured_amount,0)
       )
    THEN RAISE EXCEPTION 'FAIL 03 - Financial reconciliation'; END IF;
    RAISE NOTICE 'PASS 03 - Financial totals and ratios reconciled';

    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES (prefix||'_1','Origin test','Bauru','SP') RETURNING branch_id INTO b1;
    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES (prefix||'_2','Current test','Bauru','SP') RETURNING branch_id INTO b2;
    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES (prefix||'_3','Empty test','Bauru','SP') RETURNING branch_id INTO b3;
    INSERT INTO public.members(current_branch_id,segment,joined_at)
        VALUES (b2,'PF',DATE '2025-01-01') RETURNING member_id INTO m;
    INSERT INTO public.credit_products(name,description)
        VALUES (prefix,'Branch test') RETURNING product_id INTO c;
    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES (m,c,b1,1000,0.02,2,'SAC',DATE '2026-01-01') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES (l,1,DATE '2026-02-01',500,20) RETURNING installment_id INTO i1;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES (l,2,DATE '2026-03-01',500,10) RETURNING installment_id INTO i2;
    INSERT INTO public.payments(member_id,paid_at,amount)
        VALUES (m,DATE '2026-02-05',300) RETURNING payment_id INTO p;
    INSERT INTO public.payment_allocations(payment_id,installment_id,amount)
        VALUES (p,i1,200),(p,i2,100);

    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES (m,c,b1,100,0,1,'SAC',DATE '2026-02-01') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES (l,1,DATE '2026-04-01',100,0);
    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES (m,c,b2,100,0,1,'SAC',DATE '2026-02-01') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES (l,1,DATE '2026-04-01',100,0);
    SET CONSTRAINTS ALL IMMEDIATE;

    SELECT * INTO STRICT r FROM public.branch_indicators(fixture_ref) s WHERE s.branch_id=b1;
    IF ROW(r.loan_count,r.borrower_count,r.contracted_principal,r.contracted_installment_amount,
           r.paid_amount,r.outstanding_amount,r.matured_amount,r.overdue_amount,r.overdue_ratio)
       IS DISTINCT FROM ROW(2::bigint,1::bigint,1100::numeric,1130::numeric,
           300::numeric,830::numeric,520::numeric,320::numeric,320::numeric/520::numeric)
    THEN RAISE EXCEPTION 'FAIL 04 - Origin branch fixture'; END IF;
    RAISE NOTICE 'PASS 04 - Origin branch, distinct counts, split payment and weighted ratio';

    SELECT * INTO STRICT r FROM public.branch_indicators(fixture_ref) s WHERE s.branch_id=b2;
    IF ROW(r.loan_count,r.borrower_count,r.contracted_principal,r.contracted_installment_amount,
           r.paid_amount,r.outstanding_amount,r.matured_amount,r.overdue_amount,r.overdue_ratio)
       IS DISTINCT FROM ROW(1::bigint,1::bigint,100::numeric,100::numeric,
           0::numeric,100::numeric,0::numeric,0::numeric,NULL::numeric)
    THEN RAISE EXCEPTION 'FAIL 05 - Unmatured branch fixture'; END IF;
    RAISE NOTICE 'PASS 05 - Future installments and undefined overdue ratio';

    SELECT * INTO STRICT r FROM public.branch_indicators(fixture_ref) s WHERE s.branch_id=b3;
    IF ROW(r.loan_count,r.borrower_count,r.contracted_principal,r.contracted_installment_amount,
           r.paid_amount,r.outstanding_amount,r.matured_amount,r.overdue_amount,r.overdue_ratio)
       IS DISTINCT FROM ROW(0::bigint,0::bigint,0::numeric,0::numeric,
           0::numeric,0::numeric,0::numeric,0::numeric,NULL::numeric)
    THEN RAISE EXCEPTION 'FAIL 06 - Empty branch fixture'; END IF;
    RAISE NOTICE 'PASS 06 - Empty branch retained with zero totals and NULL ratio';
    RAISE NOTICE 'SUCCESS: 6 branch indicator checks passed. Rolling back fixture.';
END;
$test$;
ROLLBACK;
