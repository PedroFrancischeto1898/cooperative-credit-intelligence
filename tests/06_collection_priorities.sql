-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 06 | Q-04 validation (test)
-- PURPOSE: Verify borrower aggregation, reconciliation, independent ranks and ties.
-- REQUIRES: 03, 04 and 06.
-- ============================================================================

-- Q-04: execute after schema, integrity and analytical functions 03-06.
-- Fixture rows are rolled back; identity sequences may advance.
BEGIN ISOLATION LEVEL READ COMMITTED;
SET CONSTRAINTS ALL DEFERRED;
DO $test$
DECLARE
    ref date := DATE '2026-12-01';
    prefix text := 'COLL_' || txid_current()::text;
    b bigint; current_b bigint; c bigint;
    m bigint; m1 bigint; m2 bigint; m3 bigint;
    l bigint; i bigint; p bigint;
    n integer; r record;
BEGIN
    IF (SELECT count(*) FROM public.collection_priorities(ref)) <>
       (SELECT count(DISTINCT member_id) FROM public.installment_snapshot(ref) WHERE overdue_amount>0)
       OR EXISTS (SELECT member_id FROM public.collection_priorities(ref)
                  GROUP BY member_id HAVING count(*)<>1)
       OR EXISTS (SELECT 1 FROM public.collection_priorities(ref) WHERE overdue_amount<=0)
    THEN RAISE EXCEPTION 'FAIL 01 - Borrower grain'; END IF;
    RAISE NOTICE 'PASS 01 - One row per overdue borrower';

    IF (SELECT coalesce(sum(overdue_amount),0) FROM public.collection_priorities(ref))
       <> (SELECT coalesce(sum(overdue_amount),0) FROM public.branch_indicators(ref))
       OR (SELECT coalesce(sum(overdue_installment_count),0) FROM public.collection_priorities(ref))
       <> (SELECT count(*) FROM public.installment_snapshot(ref) WHERE overdue_amount>0)
    THEN RAISE EXCEPTION 'FAIL 02 - Overdue reconciliation'; END IF;
    RAISE NOTICE 'PASS 02 - Amount and installment count reconciled';

    IF EXISTS (SELECT 1 FROM public.collection_priorities(ref) s
        WHERE s.amount_rank <> 1+(SELECT count(*) FROM public.collection_priorities(ref) t
                                  WHERE t.overdue_amount>s.overdue_amount)
           OR s.age_rank <> 1+(SELECT count(*) FROM public.collection_priorities(ref) t
                               WHERE t.max_days_overdue>s.max_days_overdue)
           OR s.overdue_ratio IS DISTINCT FROM s.overdue_amount/NULLIF(s.matured_amount,0))
    THEN RAISE EXCEPTION 'FAIL 03 - Independent ranks or ratio'; END IF;
    RAISE NOTICE 'PASS 03 - Both ranks and ratios verified';

    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES (prefix||'_1','Origin fixture','Bauru','SP') RETURNING branch_id INTO b;
    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES (prefix||'_2','Current fixture','Bauru','SP') RETURNING branch_id INTO current_b;
    INSERT INTO public.credit_products(name,description)
        VALUES (prefix,'Collection fixture') RETURNING product_id INTO c;

    -- m1: two overdue installments on one loan, one fully paid loan.
    -- m2: same overdue amount and age as m1, but only one overdue installment.
    -- m3: no overdue balance (future installment).
    FOR n IN 1..3 LOOP
        INSERT INTO public.members(current_branch_id,segment,joined_at)
            VALUES (current_b,'PF',DATE '2025-01-01') RETURNING member_id INTO m;
        IF n=1 THEN
            m1:=m;
            INSERT INTO public.loans(member_id,product_id,originating_branch_id,
                principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
                VALUES(m,c,b,300,0,3,'SAC',DATE '2026-09-01') RETURNING loan_id INTO l;
            INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
                VALUES(l,1,DATE '2026-10-01',100,0),(l,2,DATE '2026-11-01',100,0),
                      (l,3,DATE '2026-12-01',100,0);
            INSERT INTO public.loans(member_id,product_id,originating_branch_id,
                principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
                VALUES(m,c,b,200,0,1,'SAC',DATE '2026-09-01') RETURNING loan_id INTO l;
            INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
                VALUES(l,1,DATE '2026-10-01',200,0) RETURNING installment_id INTO i;
            INSERT INTO public.payments(member_id,paid_at,amount)
                VALUES(m,DATE '2026-10-01',200) RETURNING payment_id INTO p;
            INSERT INTO public.payment_allocations(payment_id,installment_id,amount) VALUES(p,i,200);
        ELSE
            IF n=2 THEN m2:=m; ELSE m3:=m; END IF;
            INSERT INTO public.loans(member_id,product_id,originating_branch_id,
                principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
                VALUES(m,c,b,200,0,1,'SAC',
                    CASE WHEN n=2 THEN DATE '2026-09-01' ELSE DATE '2026-11-02' END)
                RETURNING loan_id INTO l;
            INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
                VALUES(l,1,CASE WHEN n=2 THEN DATE '2026-10-01' ELSE DATE '2026-12-02' END,200,0);
        END IF;
    END LOOP;
    SET CONSTRAINTS ALL IMMEDIATE;

    SELECT * INTO STRICT r FROM public.collection_priorities(ref) s WHERE s.member_id=m1;
    IF ROW(r.loan_count,r.overdue_loan_count,r.overdue_installment_count,
           r.outstanding_amount,r.matured_amount,r.overdue_amount,r.max_days_overdue,
           r.current_branch_id,r.overdue_ratio)
       IS DISTINCT FROM ROW(2::bigint,1::bigint,2::bigint,300::numeric,400::numeric,
                            200::numeric,61,current_b,0.5::numeric)
    THEN RAISE EXCEPTION 'FAIL 04 - Borrower aggregation fixture'; END IF;
    RAISE NOTICE 'PASS 04 - Full portfolio denominator, conditional counts and current branch';

    IF NOT EXISTS (SELECT 1 FROM public.collection_priorities(ref) s
                   WHERE s.member_id=m2 AND s.amount_rank=r.amount_rank AND s.age_rank=r.age_rank
                         AND s.overdue_amount=200 AND s.overdue_installment_count=1)
       OR EXISTS (SELECT 1 FROM public.collection_priorities(ref) s WHERE s.member_id=m3)
    THEN RAISE EXCEPTION 'FAIL 05 - Ties or non-overdue exclusion'; END IF;
    RAISE NOTICE 'PASS 05 - Equal values share ranks and non-overdue borrower excluded';
    RAISE NOTICE 'SUCCESS: 5 collection priority checks passed. Rolling back fixture.';
END;
$test$;
ROLLBACK;
