-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 09 | Q-07 validation (test)
-- PURPOSE: Verify SAC/Price indicators, contract-grain averages and reconciliation.
-- REQUIRES: 01, 02, 03, 04 and 09.
-- ============================================================================

-- Test fixtures are rolled back; identity sequences may advance.
BEGIN ISOLATION LEVEL READ COMMITTED;
SET CONSTRAINTS ALL DEFERRED;
DO $test$
DECLARE
    ref date := DATE '2026-12-01';
    prefix text := 'AMORT_' || txid_current()::text;
    b bigint; m bigint; c bigint; l bigint; i bigint; p bigint;
    r record; before_sac record; before_price record;
BEGIN
    IF (SELECT count(*) FROM public.amortization_indicators(ref)) <> 2
       OR (SELECT count(DISTINCT amortization_system) FROM public.amortization_indicators(ref)
           WHERE amortization_system IN ('SAC','PRICE')) <> 2
    THEN RAISE EXCEPTION 'FAIL 01 - System grain'; END IF;
    RAISE NOTICE 'PASS 01 - Exactly one row for each amortization system';

    IF EXISTS (
        SELECT 1 FROM public.amortization_indicators(ref) s
        WHERE s.loan_count <> (SELECT count(*) FROM public.loans x
              WHERE x.amortization_system=s.amortization_system AND x.contracted_at<=ref)
        OR s.borrower_count <> (SELECT count(DISTINCT x.member_id) FROM public.loans x
              WHERE x.amortization_system=s.amortization_system AND x.contracted_at<=ref)
        OR s.contracted_principal <> (SELECT coalesce(sum(x.principal_amount),0) FROM public.loans x
              WHERE x.amortization_system=s.amortization_system AND x.contracted_at<=ref)
        OR s.average_loan_amount IS DISTINCT FROM (SELECT avg(x.principal_amount) FROM public.loans x
              WHERE x.amortization_system=s.amortization_system AND x.contracted_at<=ref)
        OR s.average_term_months IS DISTINCT FROM (SELECT avg(x.term_months) FROM public.loans x
              WHERE x.amortization_system=s.amortization_system AND x.contracted_at<=ref)
        OR s.average_monthly_interest_rate IS DISTINCT FROM
              (SELECT avg(x.monthly_interest_rate) FROM public.loans x
               WHERE x.amortization_system=s.amortization_system AND x.contracted_at<=ref)
        OR s.contracted_installment_amount <> s.contracted_principal+s.contracted_interest
        OR s.contracted_installment_amount <> s.paid_amount+s.outstanding_amount
        OR s.overdue_amount<0 OR s.overdue_amount>s.outstanding_amount
        OR s.overdue_amount>s.matured_amount
        OR s.overdue_ratio IS DISTINCT FROM s.overdue_amount/NULLIF(s.matured_amount,0)
    ) THEN RAISE EXCEPTION 'FAIL 02 - Loan-grain averages or financial identities'; END IF;
    RAISE NOTICE 'PASS 02 - Counts, contract-grain averages and financial identities';

    IF (SELECT ROW(sum(loan_count),sum(contracted_principal),sum(contracted_installment_amount),
                   sum(paid_amount),sum(outstanding_amount),sum(matured_amount),sum(overdue_amount))
        FROM public.amortization_indicators(ref))
       IS DISTINCT FROM
       (SELECT ROW(coalesce(sum(loan_count),0),coalesce(sum(contracted_principal),0),
                   coalesce(sum(contracted_installment_amount),0),coalesce(sum(paid_amount),0),
                   coalesce(sum(outstanding_amount),0),coalesce(sum(matured_amount),0),
                   coalesce(sum(overdue_amount),0))
        FROM public.branch_indicators(ref))
    THEN RAISE EXCEPTION 'FAIL 03 - Portfolio reconciliation'; END IF;
    RAISE NOTICE 'PASS 03 - Portfolio totals reconcile with branch indicators';

    -- Use a reference before the synthetic portfolio to isolate the fixture.
    ref := DATE '2001-04-01';
    SELECT * INTO STRICT before_sac FROM public.amortization_indicators(ref) s WHERE s.amortization_system='SAC';
    SELECT * INTO STRICT before_price FROM public.amortization_indicators(ref) s WHERE s.amortization_system='PRICE';
    IF before_sac.loan_count<>0 OR before_price.loan_count<>0
       OR before_sac.average_term_months IS NOT NULL OR before_price.average_monthly_interest_rate IS NOT NULL
       OR before_sac.overdue_ratio IS NOT NULL OR before_price.overdue_ratio IS NOT NULL
    THEN RAISE EXCEPTION 'FAIL 04 - Empty historical portfolio'; END IF;
    RAISE NOTICE 'PASS 04 - Empty systems retained with undefined averages and ratios';

    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES(prefix,'Amortization fixture','Bauru','SP') RETURNING branch_id INTO b;
    INSERT INTO public.members(current_branch_id,segment,joined_at)
        VALUES(b,'PF',DATE '2000-01-01') RETURNING member_id INTO m;
    INSERT INTO public.credit_products(name,description)
        VALUES(prefix,'Amortization fixture') RETURNING product_id INTO c;

    -- SAC loan 1: one installment, principal 100, rate 1%.
    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES(m,c,b,100,0.01,1,'SAC',DATE '2001-01-01') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,1,DATE '2001-02-01',100,1) RETURNING installment_id INTO i;
    INSERT INTO public.payments(member_id,paid_at,amount)
        VALUES(m,ref,51) RETURNING payment_id INTO p;
    INSERT INTO public.payment_allocations(payment_id,installment_id,amount) VALUES(p,i,51);

    -- SAC loan 2: three installments, principal 300, rate 3%.
    -- Contract-grain means: principal 200, term 2, rate 2%.
    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES(m,c,b,300,0.03,3,'SAC',DATE '2001-01-01') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,1,DATE '2001-02-01',100,9),(l,2,DATE '2001-03-01',100,6),
              (l,3,ref,100,3);
    -- A future Price contract must not affect the historical comparison.
    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES(m,c,b,100,0,1,'PRICE',ref+1) RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,1,DATE '2001-05-02',100,0);
    SET CONSTRAINTS ALL IMMEDIATE;

    SELECT * INTO STRICT r FROM public.amortization_indicators(ref) s WHERE s.amortization_system='SAC';
    IF ROW(r.loan_count,r.borrower_count,r.contracted_principal,r.average_loan_amount,
           r.average_term_months,r.average_monthly_interest_rate,r.contracted_interest,
           r.contracted_installment_amount,r.paid_amount,r.outstanding_amount,
           r.matured_amount,r.overdue_amount)
       IS DISTINCT FROM ROW(2::bigint,1::bigint,400::numeric,200::numeric,
           2::numeric,0.02::numeric,19::numeric,419::numeric,51::numeric,368::numeric,
           316::numeric,265::numeric)
       OR r.overdue_ratio IS DISTINCT FROM 265::numeric/316::numeric
    THEN RAISE EXCEPTION 'FAIL 05 - SAC fixture'; END IF;
    SELECT * INTO STRICT r FROM public.amortization_indicators(ref) s WHERE s.amortization_system='PRICE';
    IF r.loan_count<>0 OR r.average_loan_amount IS NOT NULL OR r.overdue_ratio IS NOT NULL
    THEN RAISE EXCEPTION 'FAIL 05 - Future Price contract included'; END IF;
    RAISE NOTICE 'PASS 05 - Unequal loan terms, partial payment, maturity boundary and future exclusion';
    RAISE NOTICE 'SUCCESS: 5 amortization indicator checks passed. Rolling back fixture.';
END;
$test$;
ROLLBACK;
