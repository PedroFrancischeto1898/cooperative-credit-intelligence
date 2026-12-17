-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 05 | Q-03 validation (test)
-- PURPOSE: Check aging boundaries, shares and reconciliation with branch indicators.
-- REQUIRES: 03, 04 and 05.
-- ============================================================================

-- Q-03. Run after analytical functions 03, 04 and 05.
-- Fixture records are rolled back; identity sequences may advance.
BEGIN ISOLATION LEVEL READ COMMITTED;
SET CONSTRAINTS ALL DEFERRED;
DO $test$
DECLARE
    ref date := DATE '2026-12-01';
    prefix text := 'AGE_' || txid_current()::text;
    b bigint; empty_b bigint; m bigint; c bigint;
    l bigint; i bigint; p bigint; d integer;
    e record; r record;
BEGIN
    IF (SELECT count(*) FROM public.branch_aging(ref)) <>
       5*(SELECT count(*) FROM public.branches)
       OR EXISTS (
           SELECT branch_id FROM public.branch_aging(ref)
           GROUP BY branch_id HAVING count(*)<>5 OR count(DISTINCT aging_order)<>5
               OR min(aging_order)<>1 OR max(aging_order)<>5
       ) THEN RAISE EXCEPTION 'FAIL 01 - Aging grain'; END IF;
    RAISE NOTICE 'PASS 01 - Five bands per branch';

    IF EXISTS (
        SELECT 1 FROM public.branch_indicators(ref) b0
        WHERE b0.overdue_amount IS DISTINCT FROM
            (SELECT sum(a.overdue_amount) FROM public.branch_aging(ref) a
             WHERE a.branch_id=b0.branch_id)
        OR (SELECT count(*) FROM public.installment_snapshot(ref) s
            WHERE s.branch_id=b0.branch_id AND s.overdue_amount>0)
            IS DISTINCT FROM
            (SELECT sum(a.overdue_installment_count) FROM public.branch_aging(ref) a
             WHERE a.branch_id=b0.branch_id)
    ) THEN RAISE EXCEPTION 'FAIL 02 - Aging reconciliation'; END IF;
    RAISE NOTICE 'PASS 02 - Amounts and installment counts reconciled';

    IF EXISTS (
        SELECT 1 FROM public.branch_aging(ref) a
        GROUP BY a.branch_id
        HAVING (sum(a.overdue_amount)>0 AND
               (count(a.overdue_share)<>5 OR abs(sum(a.overdue_share)-1)>0.000000000001))
            OR (sum(a.overdue_amount)=0 AND count(a.overdue_share)<>0)
    ) THEN RAISE EXCEPTION 'FAIL 03 - Share totals'; END IF;
    RAISE NOTICE 'PASS 03 - Branch shares sum to one or are undefined';

    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES (prefix||'_1','Aging fixture','Bauru','SP') RETURNING branch_id INTO b;
    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES (prefix||'_2','Empty fixture','Bauru','SP') RETURNING branch_id INTO empty_b;
    INSERT INTO public.members(current_branch_id,segment,joined_at)
        VALUES (b,'PF',DATE '2025-01-01') RETURNING member_id INTO m;
    INSERT INTO public.credit_products(name,description)
        VALUES (prefix,'Aging fixture') RETURNING product_id INTO c;

    -- One zero-rate one-month loan for each exact day boundary.
    FOREACH d IN ARRAY ARRAY[-1,0,1,30,31,60,61,90,91,180,181,182] LOOP
        INSERT INTO public.loans(member_id,product_id,originating_branch_id,
            principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
            VALUES (m,c,b,100,0,1,'SAC',((ref-d)-INTERVAL '1 month')::date)
            RETURNING loan_id INTO l;
        INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
            VALUES (l,1,ref-d,100,0) RETURNING installment_id INTO i;
        IF d IN (181,182) THEN
            INSERT INTO public.payments(member_id,paid_at,amount)
                VALUES (m,ref,CASE WHEN d=181 THEN 50 ELSE 100 END)
                RETURNING payment_id INTO p;
            INSERT INTO public.payment_allocations(payment_id,installment_id,amount)
                VALUES (p,i,CASE WHEN d=181 THEN 50 ELSE 100 END);
        END IF;
    END LOOP;
    SET CONSTRAINTS ALL IMMEDIATE;

    FOR e IN SELECT * FROM (VALUES
        (1,'1-30',2,200),(2,'31-60',2,200),(3,'61-90',2,200),
        (4,'91-180',2,200),(5,'181+',1,50)
    ) AS v(band,label,n,amount) LOOP
        SELECT * INTO STRICT r FROM public.branch_aging(ref) a
            WHERE a.branch_id=b AND a.aging_order=e.band;
        IF r.aging_band IS DISTINCT FROM e.label
           OR r.overdue_installment_count IS DISTINCT FROM e.n::bigint
           OR r.overdue_amount IS DISTINCT FROM e.amount::numeric
           OR r.overdue_share IS NULL
           OR abs(r.overdue_share-e.amount::numeric/850::numeric)>0.000000000001
        THEN RAISE EXCEPTION 'FAIL - Aging boundary %',e.band; END IF;
    END LOOP;
    RAISE NOTICE 'PASS 04 - All boundaries, partial payment and exclusion of settled/future/today';

    IF (SELECT count(*) FROM public.branch_aging(ref) a
        WHERE a.branch_id=empty_b AND a.overdue_amount=0
        AND a.overdue_installment_count=0 AND a.overdue_share IS NULL)<>5
    THEN RAISE EXCEPTION 'FAIL 05 - Empty branch'; END IF;
    RAISE NOTICE 'PASS 05 - Empty branch has all five bands and undefined shares';
    RAISE NOTICE 'SUCCESS: 5 aging checks passed. Rolling back fixture.';
END;
$test$;
ROLLBACK;
