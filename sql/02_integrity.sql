-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 02 | Transactional integrity
-- PURPOSE: Install financial locking and validation triggers.
-- REQUIRES: 01; run before loading synthetic data.
-- ============================================================================

-- Install once after 01_schema.sql, before loading data.
-- Designed for READ COMMITTED. Deferred checks inspect final transaction state.
-- Lock affected payment, installment and loan rows before child mutations.
-- Parent-row updates already acquire tuple locks. Deadlocks can still occur:
-- PostgreSQL aborts a participant; callers must roll back/retry as appropriate.
-- Administrative bypass (DDL, disabling triggers) is outside the guarantee.
BEGIN;

CREATE FUNCTION public.lock_financial_write() RETURNS trigger
LANGUAGE plpgsql VOLATILE SET search_path = pg_catalog, public AS $$
DECLARE
    p_ids bigint[] := ARRAY[]::bigint[];
    i_ids bigint[] := ARRAY[]::bigint[];
    l_ids bigint[] := ARRAY[]::bigint[];
BEGIN
    IF current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'Financial writes require READ COMMITTED' USING ERRCODE = '25000';
    END IF;
    CASE TG_TABLE_NAME
    WHEN 'payment_allocations' THEN
        IF TG_OP <> 'INSERT' THEN
            p_ids := array_append(p_ids, OLD.payment_id);
            i_ids := array_append(i_ids, OLD.installment_id);
        END IF;
        IF TG_OP <> 'DELETE' THEN
            p_ids := array_append(p_ids, NEW.payment_id);
            i_ids := array_append(i_ids, NEW.installment_id);
        END IF;
        PERFORM 1 FROM public.payments WHERE payment_id = ANY(p_ids)
            ORDER BY payment_id FOR UPDATE;
    WHEN 'payments' THEN
        -- Existing payment row is already locked by UPDATE/DELETE.
        -- No allocation can change while we hold that lock.
        IF TG_OP <> 'INSERT' THEN
            SELECT ARRAY(SELECT installment_id FROM public.payment_allocations
                WHERE payment_id = OLD.payment_id) INTO i_ids;
        END IF;
    WHEN 'installments' THEN
        -- Existing installment row is already locked by UPDATE/DELETE.
        IF TG_OP <> 'INSERT' THEN
            l_ids := array_append(l_ids, OLD.loan_id);
        END IF;
        IF TG_OP <> 'DELETE' THEN
            l_ids := array_append(l_ids, NEW.loan_id);
        END IF;
    WHEN 'loans' THEN
        -- Existing loan row is already locked by UPDATE/DELETE.
        NULL;
    END CASE;

    IF cardinality(i_ids) > 0 THEN
        PERFORM 1 FROM public.installments WHERE installment_id = ANY(i_ids)
            ORDER BY installment_id FOR UPDATE;
        -- Separate query after locking: see the current loan links.
        SELECT ARRAY(SELECT DISTINCT loan_id FROM public.installments
            WHERE installment_id = ANY(i_ids)) INTO l_ids;
    END IF;
    IF cardinality(l_ids) > 0 THEN
        PERFORM 1 FROM public.loans WHERE loan_id = ANY(l_ids)
            ORDER BY loan_id FOR UPDATE;
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;

CREATE FUNCTION public.check_loan(p_id bigint) RETURNS void
LANGUAGE plpgsql VOLATILE SET search_path = pg_catalog, public AS $$
DECLARE
    rec public.loans%ROWTYPE;
    n bigint;
    total numeric;
    first_no integer;
    last_no integer;
BEGIN
    SELECT * INTO rec FROM public.loans WHERE loan_id = p_id;
    IF NOT FOUND THEN RETURN; END IF;
    SELECT count(*), coalesce(sum(principal_amount), 0),
           min(installment_number), max(installment_number)
      INTO n, total, first_no, last_no
      FROM public.installments WHERE loan_id = p_id;
    IF n <> rec.term_months OR total <> rec.principal_amount
       OR first_no IS DISTINCT FROM 1 OR last_no IS DISTINCT FROM rec.term_months THEN
        RAISE EXCEPTION 'Invalid schedule for loan %', p_id USING ERRCODE = '23514';
    END IF;
    IF EXISTS (SELECT 1 FROM public.installments
               WHERE loan_id = p_id AND due_date < rec.contracted_at) THEN
        RAISE EXCEPTION 'Due date before contract for loan %', p_id USING ERRCODE = '23514';
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.installments i
        JOIN public.payment_allocations a USING (installment_id)
        JOIN public.payments p USING (payment_id)
        WHERE i.loan_id = p_id
          AND (p.member_id <> rec.member_id OR p.paid_at < rec.contracted_at)
    ) THEN
        RAISE EXCEPTION 'Payment borrower/date incompatible with loan %', p_id USING ERRCODE = '23514';
    END IF;
END;
$$;

CREATE FUNCTION public.check_payment(p_id bigint) RETURNS void
LANGUAGE plpgsql VOLATILE SET search_path = pg_catalog, public AS $$
DECLARE
    rec public.payments%ROWTYPE;
    total numeric;
BEGIN
    SELECT * INTO rec FROM public.payments WHERE payment_id = p_id;
    IF NOT FOUND THEN RETURN; END IF;
    SELECT coalesce(sum(amount), 0) INTO total
        FROM public.payment_allocations WHERE payment_id = p_id;
    IF total <> rec.amount THEN
        RAISE EXCEPTION 'Allocation total differs from payment %', p_id USING ERRCODE = '23514';
    END IF;
    IF EXISTS (
        SELECT 1 FROM public.payment_allocations a
        JOIN public.installments i USING (installment_id)
        JOIN public.loans l USING (loan_id)
        WHERE a.payment_id = p_id
          AND (l.member_id <> rec.member_id OR rec.paid_at < l.contracted_at)
    ) THEN
        RAISE EXCEPTION 'Payment % has incompatible borrower/date', p_id USING ERRCODE = '23514';
    END IF;
END;
$$;

CREATE FUNCTION public.check_installment(p_id bigint) RETURNS void
LANGUAGE plpgsql VOLATILE SET search_path = pg_catalog, public AS $$
DECLARE
    rec public.installments%ROWTYPE;
    total numeric;
BEGIN
    SELECT * INTO rec FROM public.installments WHERE installment_id = p_id;
    IF NOT FOUND THEN RETURN; END IF;
    SELECT coalesce(sum(amount), 0) INTO total
        FROM public.payment_allocations WHERE installment_id = p_id;
    IF total > rec.principal_amount + rec.interest_amount THEN
        RAISE EXCEPTION 'Overpayment of installment %', p_id USING ERRCODE = '23514';
    END IF;
END;
$$;

CREATE FUNCTION public.validate_financial_write() RETURNS trigger
LANGUAGE plpgsql VOLATILE SET search_path = pg_catalog, public AS $$
BEGIN
    CASE TG_TABLE_NAME
    WHEN 'loans' THEN
        IF TG_OP <> 'INSERT' THEN PERFORM public.check_loan(OLD.loan_id); END IF;
        IF TG_OP <> 'DELETE' THEN PERFORM public.check_loan(NEW.loan_id); END IF;
    WHEN 'installments' THEN
        IF TG_OP <> 'INSERT' THEN
            PERFORM public.check_loan(OLD.loan_id);
            PERFORM public.check_installment(OLD.installment_id);
        END IF;
        IF TG_OP <> 'DELETE' THEN
            PERFORM public.check_loan(NEW.loan_id);
            PERFORM public.check_installment(NEW.installment_id);
        END IF;
    WHEN 'payments' THEN
        IF TG_OP <> 'INSERT' THEN PERFORM public.check_payment(OLD.payment_id); END IF;
        IF TG_OP <> 'DELETE' THEN PERFORM public.check_payment(NEW.payment_id); END IF;
    WHEN 'payment_allocations' THEN
        IF TG_OP <> 'INSERT' THEN
            PERFORM public.check_payment(OLD.payment_id);
            PERFORM public.check_installment(OLD.installment_id);
        END IF;
        IF TG_OP <> 'DELETE' THEN
            PERFORM public.check_payment(NEW.payment_id);
            PERFORM public.check_installment(NEW.installment_id);
        END IF;
    END CASE;
    RETURN NULL;
END;
$$;

CREATE FUNCTION public.reject_financial_truncate() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog, public AS $$
BEGIN
    RAISE EXCEPTION 'TRUNCATE is prohibited on financial tables; use transactional DELETE'
        USING ERRCODE = '0A000';
END;
$$;

DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['loans', 'installments', 'payments', 'payment_allocations'] LOOP
        EXECUTE format(
            'CREATE TRIGGER financial_lock BEFORE INSERT OR UPDATE OR DELETE ON public.%I
             FOR EACH ROW EXECUTE FUNCTION public.lock_financial_write()', t);
        EXECUTE format(
            'CREATE CONSTRAINT TRIGGER financial_validate AFTER INSERT OR UPDATE OR DELETE ON public.%I
             DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
             EXECUTE FUNCTION public.validate_financial_write()', t);
        EXECUTE format(
            'CREATE TRIGGER financial_no_truncate BEFORE TRUNCATE ON public.%I
             FOR EACH STATEMENT EXECUTE FUNCTION public.reject_financial_truncate()', t);
    END LOOP;
END;
$$;

-- Audit existing rows if any (the intended installation is on an empty schema).
DO $$
DECLARE
    k bigint;
BEGIN
    FOR k IN SELECT loan_id FROM public.loans LOOP
        PERFORM public.check_loan(k);
    END LOOP;
    FOR k IN SELECT payment_id FROM public.payments LOOP
        PERFORM public.check_payment(k);
    END LOOP;
    FOR k IN SELECT installment_id FROM public.installments LOOP
        PERFORM public.check_installment(k);
    END LOOP;
END;
$$;
COMMIT;
