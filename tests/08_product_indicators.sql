-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 08 | Q-06 validation (test)
-- PURPOSE: Verify credit product indicators, reconciliations and empty products.
-- REQUIRES: 01, 02, 03, 04 and 08.
-- ============================================================================

-- Fixture rows are rolled back; identity sequences may advance.
BEGIN ISOLATION LEVEL READ COMMITTED;
SET CONSTRAINTS ALL DEFERRED;
DO $test$
DECLARE
    ref date := DATE '2026-12-01';
    prefix text := 'PROD_' || txid_current()::text;
    b bigint; m bigint; c bigint; empty_c bigint; l bigint; i bigint; p bigint;
    r record;
BEGIN
    IF (SELECT count(*) FROM public.product_indicators(ref)) <>
       (SELECT count(*) FROM public.credit_products)
       OR EXISTS (SELECT product_id FROM public.product_indicators(ref)
                  GROUP BY product_id HAVING count(*)<>1)
    THEN RAISE EXCEPTION 'FAIL 01 - Product grain'; END IF;
    RAISE NOTICE 'PASS 01 - One row per registered product';

    IF EXISTS (
        SELECT 1 FROM public.product_indicators(ref) s
        WHERE s.loan_count <> (SELECT count(*) FROM public.loans l0
                    WHERE l0.product_id=s.product_id AND l0.contracted_at<=ref)
        OR s.borrower_count <> (SELECT count(DISTINCT l0.member_id) FROM public.loans l0
                    WHERE l0.product_id=s.product_id AND l0.contracted_at<=ref)
        OR s.contracted_principal <> (SELECT coalesce(sum(l0.principal_amount),0)
                    FROM public.loans l0 WHERE l0.product_id=s.product_id AND l0.contracted_at<=ref)
        OR s.average_loan_amount IS DISTINCT FROM s.contracted_principal/NULLIF(s.loan_count,0)
        OR s.contracted_installment_amount <> s.contracted_principal+s.contracted_interest
        OR s.contracted_installment_amount <> s.paid_amount+s.outstanding_amount
        OR s.overdue_amount<0 OR s.overdue_amount>s.outstanding_amount
        OR s.overdue_amount>s.matured_amount
        OR s.overdue_ratio IS DISTINCT FROM s.overdue_amount/NULLIF(s.matured_amount,0)
    ) THEN RAISE EXCEPTION 'FAIL 02 - Product counts or arithmetic'; END IF;
    RAISE NOTICE 'PASS 02 - Counts, principal, averages and arithmetic';

    IF (SELECT ROW(coalesce(sum(loan_count),0),coalesce(sum(contracted_principal),0),
                   coalesce(sum(contracted_installment_amount),0),coalesce(sum(paid_amount),0),
                   coalesce(sum(outstanding_amount),0),coalesce(sum(matured_amount),0),
                   coalesce(sum(overdue_amount),0))
        FROM public.product_indicators(ref))
       IS DISTINCT FROM
       (SELECT ROW(coalesce(sum(loan_count),0),coalesce(sum(contracted_principal),0),
                   coalesce(sum(contracted_installment_amount),0),coalesce(sum(paid_amount),0),
                   coalesce(sum(outstanding_amount),0),coalesce(sum(matured_amount),0),
                   coalesce(sum(overdue_amount),0))
        FROM public.branch_indicators(ref))
    THEN RAISE EXCEPTION 'FAIL 03 - Portfolio reconciliation'; END IF;
    RAISE NOTICE 'PASS 03 - Portfolio totals reconcile with branch indicators';

    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES(prefix,'Product fixture','Bauru','SP') RETURNING branch_id INTO b;
    INSERT INTO public.members(current_branch_id,segment,joined_at)
        VALUES(b,'PF',DATE '2025-01-01') RETURNING member_id INTO m;
    INSERT INTO public.credit_products(name,description)
        VALUES(prefix||'_1','Product fixture') RETURNING product_id INTO c;
    INSERT INTO public.credit_products(name,description)
        VALUES(prefix||'_2','Empty product fixture') RETURNING product_id INTO empty_c;

    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES(m,c,b,200,0.02,2,'SAC',DATE '2026-10-01') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,1,DATE '2026-11-01',100,4) RETURNING installment_id INTO i;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,2,ref,100,2);
    INSERT INTO public.payments(member_id,paid_at,amount)
        VALUES(m,ref,52) RETURNING payment_id INTO p;
    INSERT INTO public.payment_allocations(payment_id,installment_id,amount) VALUES(p,i,52);

    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES(m,c,b,100,0,1,'SAC',DATE '2026-11-15') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES(l,1,DATE '2026-12-15',100,0);
    SET CONSTRAINTS ALL IMMEDIATE;

    SELECT * INTO STRICT r FROM public.product_indicators(ref) s WHERE s.product_id=c;
    IF ROW(r.loan_count,r.borrower_count,r.contracted_principal,r.average_loan_amount,
           r.contracted_interest,r.contracted_installment_amount,r.paid_amount,
           r.outstanding_amount,r.matured_amount,r.overdue_amount,r.overdue_ratio)
       IS DISTINCT FROM ROW(2::bigint,1::bigint,300::numeric,150::numeric,
           6::numeric,306::numeric,52::numeric,254::numeric,104::numeric,52::numeric,0.5::numeric)
    THEN RAISE EXCEPTION 'FAIL 04 - Product fixture'; END IF;
    RAISE NOTICE 'PASS 04 - Multiple loans, interest, partial payment and due-date boundary';

    SELECT * INTO STRICT r FROM public.product_indicators(ref) s WHERE s.product_id=empty_c;
    IF ROW(r.loan_count,r.borrower_count,r.contracted_principal,r.average_loan_amount,
           r.contracted_interest,r.contracted_installment_amount,r.paid_amount,
           r.outstanding_amount,r.matured_amount,r.overdue_amount,r.overdue_ratio)
       IS DISTINCT FROM ROW(0::bigint,0::bigint,0::numeric,NULL::numeric,
           0::numeric,0::numeric,0::numeric,0::numeric,0::numeric,0::numeric,NULL::numeric)
       OR NOT EXISTS (
          SELECT 1 FROM public.product_indicators(DATE '2026-10-01') s
          WHERE s.product_id=c AND s.loan_count=1 AND s.matured_amount=0 AND s.overdue_ratio IS NULL
       )
    THEN RAISE EXCEPTION 'FAIL 05 - Empty product or undefined ratio'; END IF;
    RAISE NOTICE 'PASS 05 - Empty products and no-maturity ratios';
    RAISE NOTICE 'SUCCESS: 5 product indicator checks passed. Rolling back fixture.';
END;
$test$;
ROLLBACK;
