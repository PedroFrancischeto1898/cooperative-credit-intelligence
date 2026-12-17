-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 07 | Q-05 validation (test)
-- PURPOSE: Check monthly grain, principal, counts, zero months and date boundaries.
-- REQUIRES: 01, 02 and 07.
-- ============================================================================

-- Script 07 / Q-05. Requires schema, integrity and monthly_originations().
-- Tests use an isolated fixture; ROLLBACK removes rows, not sequence increments.
BEGIN ISOLATION LEVEL READ COMMITTED;
SET CONSTRAINTS ALL DEFERRED;
DO $test$
DECLARE
    start_d date := DATE '2024-01-01';
    ref date := DATE '2026-12-01';
    prefix text := 'MO_' || txid_current()::text;
    b bigint; empty_b bigint; m bigint; c bigint; l bigint;
    e record; r record;
BEGIN
    IF (SELECT count(*) FROM public.monthly_originations(start_d,ref)) <>
        36*(SELECT count(*) FROM public.branches)
       OR EXISTS (SELECT branch_id,month_start FROM public.monthly_originations(start_d,ref)
                  GROUP BY branch_id,month_start HAVING count(*)<>1)
    THEN RAISE EXCEPTION 'FAIL 01 - Monthly grain'; END IF;
    RAISE NOTICE 'PASS 01 - One row per branch and month';

    IF (SELECT coalesce(sum(loan_count),0) FROM public.monthly_originations(start_d,ref))
       <> (SELECT count(*) FROM public.loans WHERE contracted_at BETWEEN start_d AND ref)
       OR (SELECT coalesce(sum(granted_principal),0) FROM public.monthly_originations(start_d,ref))
       <> (SELECT coalesce(sum(principal_amount),0) FROM public.loans WHERE contracted_at BETWEEN start_d AND ref)
    THEN RAISE EXCEPTION 'FAIL 02 - Portfolio reconciliation'; END IF;
    RAISE NOTICE 'PASS 02 - Contract count and principal reconciled';

    IF EXISTS (
        SELECT 1 FROM public.monthly_originations(start_d,ref) s
        WHERE s.average_loan_amount IS DISTINCT FROM s.granted_principal/NULLIF(s.loan_count,0)
           OR s.is_complete_month IS DISTINCT FROM (s.month_start < DATE '2026-12-01')
           OR s.loan_count <> (SELECT count(*) FROM public.loans x
                 WHERE x.originating_branch_id=s.branch_id
                   AND x.contracted_at BETWEEN start_d AND ref
                   AND x.contracted_at>=s.month_start
                   AND x.contracted_at<s.month_start+interval '1 month')
           OR s.granted_principal <> (SELECT coalesce(sum(x.principal_amount),0) FROM public.loans x
                 WHERE x.originating_branch_id=s.branch_id
                   AND x.contracted_at BETWEEN start_d AND ref
                   AND x.contracted_at>=s.month_start
                   AND x.contracted_at<s.month_start+interval '1 month')
    ) THEN RAISE EXCEPTION 'FAIL 03 - Per-month values or flags'; END IF;
    RAISE NOTICE 'PASS 03 - Monthly values, averages and completeness';

    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES(prefix||'_1','Monthly origin fixture','Bauru','SP') RETURNING branch_id INTO b;
    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES(prefix||'_2','Empty fixture','Bauru','SP') RETURNING branch_id INTO empty_b;
    INSERT INTO public.members(current_branch_id,segment,joined_at)
        VALUES(empty_b,'PF',DATE '2025-01-01') RETURNING member_id INTO m;
    INSERT INTO public.credit_products(name,description)
        VALUES(prefix,'Monthly fixture') RETURNING product_id INTO c;

    FOR e IN SELECT * FROM (VALUES
        (DATE '2026-01-14',900),(DATE '2026-01-15',100),
        (DATE '2026-01-31',200),(DATE '2026-03-10',300),
        (DATE '2026-03-11',800)
    ) AS v(d,principal) LOOP
        INSERT INTO public.loans(member_id,product_id,originating_branch_id,
            principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
            VALUES(m,c,b,e.principal,0,1,'SAC',e.d) RETURNING loan_id INTO l;
        INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
            VALUES(l,1,(e.d+interval '1 month')::date,e.principal,0);
    END LOOP;
    SET CONSTRAINTS ALL IMMEDIATE;

    FOR e IN SELECT * FROM (VALUES
        (DATE '2026-01-01',2,1,300,150,false),
        (DATE '2026-02-01',0,0,0,NULL::integer,true),
        (DATE '2026-03-01',1,1,300,300,false)
    ) AS v(mo,n,borrowers,principal,avg_amount,complete) LOOP
        SELECT * INTO STRICT r FROM public.monthly_originations(DATE '2026-01-15',DATE '2026-03-10') s
        WHERE s.branch_id=b AND s.month_start=e.mo;
        IF ROW(r.loan_count,r.borrower_count,r.granted_principal,r.average_loan_amount,r.is_complete_month)
           IS DISTINCT FROM ROW(e.n::bigint,e.borrowers::bigint,e.principal::numeric,
                                e.avg_amount::numeric,e.complete)
        THEN RAISE EXCEPTION 'FAIL 04 - Fixture month %',e.mo; END IF;
    END LOOP;
    RAISE NOTICE 'PASS 04 - Inclusive dates, distinct borrowers, empty month and partial months';

    IF (SELECT count(*) FROM public.monthly_originations(DATE '2026-01-15',DATE '2026-03-10') s
        WHERE s.branch_id=empty_b AND s.loan_count=0 AND s.borrower_count=0
          AND s.granted_principal=0 AND s.average_loan_amount IS NULL)<>3
       OR EXISTS (SELECT 1 FROM public.monthly_originations(DATE '2026-03-11',DATE '2026-03-10'))
    THEN RAISE EXCEPTION 'FAIL 05 - Empty branch or inverted interval'; END IF;
    RAISE NOTICE 'PASS 05 - Empty branch retained and inverted interval empty';
    RAISE NOTICE 'SUCCESS: 5 monthly origination checks passed. Rolling back fixture.';
END;
$test$;
ROLLBACK;
