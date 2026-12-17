-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 02 | Integrity validation (test)
-- PURPOSE: Exercise valid and invalid financial writes and rollback.
-- REQUIRES: 01 and 02; run after integrity installation.
-- ============================================================================

-- Run in cooperative_credit after 01_schema.sql and 02_integrity.sql.
-- Isolated fixture; rows are rolled back, although identity sequences advance.
-- SET CONSTRAINTS forces the deferred checks at each test boundary.
BEGIN ISOLATION LEVEL READ COMMITTED;
SET CONSTRAINTS ALL DEFERRED;

DO $test$
DECLARE
    b bigint;
    m bigint;
    other_m bigint;
    c bigint;
    l bigint;
    i1 bigint;
    i2 bigint;
    p bigint;
    temp_p bigint;
    temp_l bigint;
    prefix text := 'TEST_' || txid_current()::text;
BEGIN
    INSERT INTO public.branches(branch_code,name,city,state)
        VALUES (prefix,'Test branch','Bauru','SP') RETURNING branch_id INTO b;
    INSERT INTO public.members(current_branch_id,segment,joined_at)
        VALUES (b,'PF',DATE '2025-01-01') RETURNING member_id INTO m;
    INSERT INTO public.members(current_branch_id,segment,joined_at)
        VALUES (b,'PF',DATE '2025-01-01') RETURNING member_id INTO other_m;
    INSERT INTO public.credit_products(name,description)
        VALUES (prefix,'Test product') RETURNING product_id INTO c;
    INSERT INTO public.loans(member_id,product_id,originating_branch_id,
        principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
        VALUES (m,c,b,1000,0.02,2,'SAC',DATE '2026-01-01') RETURNING loan_id INTO l;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES (l,1,DATE '2026-02-01',500,20) RETURNING installment_id INTO i1;
    INSERT INTO public.installments(loan_id,installment_number,due_date,principal_amount,interest_amount)
        VALUES (l,2,DATE '2026-03-01',500,10) RETURNING installment_id INTO i2;
    INSERT INTO public.payments(member_id,paid_at,amount)
        VALUES (m,DATE '2026-02-05',600) RETURNING payment_id INTO p;
    INSERT INTO public.payment_allocations(payment_id,installment_id,amount)
        VALUES (p,i1,500),(p,i2,100);
    SET CONSTRAINTS ALL IMMEDIATE;
    RAISE NOTICE 'PASS 01 - Valid contract and payment split across installments';
    SET CONSTRAINTS ALL DEFERRED;

    BEGIN
        INSERT INTO public.loans(member_id,product_id,originating_branch_id,
            principal_amount,monthly_interest_rate,term_months,amortization_system,contracted_at)
            VALUES (m,c,b,1000,0.02,2,'SAC',DATE '2026-01-01') RETURNING loan_id INTO temp_l;
        SET CONSTRAINTS ALL IMMEDIATE;
        RAISE EXCEPTION 'FAIL 02 - Incomplete schedule accepted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM NOT LIKE 'Invalid schedule for loan %' THEN RAISE; END IF;
        RAISE NOTICE 'PASS 02 - Incomplete schedule rejected';
    END;

    BEGIN
        UPDATE public.loans SET principal_amount=1100 WHERE loan_id=l;
        SET CONSTRAINTS ALL IMMEDIATE;
        RAISE EXCEPTION 'FAIL 03 - Inconsistent principal accepted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM NOT LIKE 'Invalid schedule for loan %' THEN RAISE; END IF;
        RAISE NOTICE 'PASS 03 - Inconsistent principal rejected';
    END;

    BEGIN
        UPDATE public.payments SET amount=601 WHERE payment_id=p;
        SET CONSTRAINTS ALL IMMEDIATE;
        RAISE EXCEPTION 'FAIL 04 - Allocation mismatch accepted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM NOT LIKE 'Allocation total differs from payment %' THEN RAISE; END IF;
        RAISE NOTICE 'PASS 04 - Allocation mismatch rejected';
    END;

    BEGIN
        INSERT INTO public.payments(member_id,paid_at,amount)
            VALUES (m,DATE '2026-02-06',21) RETURNING payment_id INTO temp_p;
        INSERT INTO public.payment_allocations(payment_id,installment_id,amount)
            VALUES (temp_p,i1,21);
        SET CONSTRAINTS ALL IMMEDIATE;
        RAISE EXCEPTION 'FAIL 05 - Overpayment accepted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM NOT LIKE 'Overpayment of installment %' THEN RAISE; END IF;
        RAISE NOTICE 'PASS 05 - Overpayment rejected';
    END;

    BEGIN
        UPDATE public.installments SET due_date=DATE '2025-12-31' WHERE installment_id=i1;
        SET CONSTRAINTS ALL IMMEDIATE;
        RAISE EXCEPTION 'FAIL 06 - Invalid due date accepted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM NOT LIKE 'Due date before contract for loan %' THEN RAISE; END IF;
        RAISE NOTICE 'PASS 06 - Invalid due date rejected';
    END;

    BEGIN
        UPDATE public.payments SET paid_at=DATE '2025-12-31' WHERE payment_id=p;
        SET CONSTRAINTS ALL IMMEDIATE;
        RAISE EXCEPTION 'FAIL 07 - Invalid payment date accepted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM NOT LIKE 'Payment % has incompatible borrower/date' THEN RAISE; END IF;
        RAISE NOTICE 'PASS 07 - Invalid payment date rejected';
    END;

    BEGIN
        UPDATE public.payments SET member_id=other_m WHERE payment_id=p;
        SET CONSTRAINTS ALL IMMEDIATE;
        RAISE EXCEPTION 'FAIL 08 - Wrong borrower accepted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM NOT LIKE 'Payment % has incompatible borrower/date' THEN RAISE; END IF;
        RAISE NOTICE 'PASS 08 - Wrong borrower rejected';
    END;

    BEGIN
        DELETE FROM public.payment_allocations WHERE payment_id=p AND installment_id=i2;
        SET CONSTRAINTS ALL IMMEDIATE;
        RAISE EXCEPTION 'FAIL 09 - Incomplete allocation after delete accepted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM NOT LIKE 'Allocation total differs from payment %' THEN RAISE; END IF;
        RAISE NOTICE 'PASS 09 - Invalid deletion rejected';
    END;

    BEGIN
        UPDATE public.payment_allocations SET amount=499 WHERE payment_id=p AND installment_id=i1;
        SET CONSTRAINTS ALL IMMEDIATE;
        RAISE EXCEPTION 'FAIL 10 - Inconsistent allocation update accepted';
    EXCEPTION WHEN check_violation THEN
        IF SQLERRM NOT LIKE 'Allocation total differs from payment %' THEN RAISE; END IF;
        RAISE NOTICE 'PASS 10 - Invalid allocation update rejected';
    END;

    IF (SELECT count(*) FROM public.loans WHERE member_id=m) <> 1
        OR (SELECT principal_amount FROM public.loans WHERE loan_id=l) <> 1000
        OR (SELECT count(*) FROM public.payments WHERE member_id=m) <> 1
        OR (SELECT amount FROM public.payments WHERE payment_id=p) <> 600
        OR (SELECT count(*) FROM public.payment_allocations WHERE payment_id=p) <> 2
        OR (SELECT sum(amount) FROM public.payment_allocations WHERE payment_id=p) <> 600
        OR (SELECT paid_at FROM public.payments WHERE payment_id=p) <> DATE '2026-02-05'
        OR (SELECT due_date FROM public.installments WHERE installment_id=i1) <> DATE '2026-02-01'
    THEN RAISE EXCEPTION 'FAIL 11 - Invalid changes survived rollback'; END IF;
    SET CONSTRAINTS ALL IMMEDIATE;
    RAISE NOTICE 'PASS 11 - Original state preserved after rejected operations';
    RAISE NOTICE 'SUCCESS: 11 integrity tests passed. Rolling back fixture.';
END;
$test$;
ROLLBACK;
