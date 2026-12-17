-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 03 | Q-01
-- PURPOSE: Build a date-parameterized installment balance and status snapshot.
-- REQUIRES: 01 and 02.
-- ============================================================================

-- Q-01: one row per installment of a loan contracted by the reference date.
-- The synthetic payment history ends on 2026-12-01. Later dates are not
-- evidence of actual later payment behavior. Use finite, non-null dates.
BEGIN;

CREATE FUNCTION public.installment_snapshot(p_as_of date)
RETURNS TABLE (
    reference_date date,
    installment_id bigint,
    loan_id bigint,
    member_id bigint,
    branch_id bigint,
    product_id bigint,
    amortization_system text,
    installment_number integer,
    due_date date,
    principal_amount numeric,
    interest_amount numeric,
    installment_amount numeric,
    paid_amount numeric,
    outstanding_amount numeric,
    overdue_amount numeric,
    matured_amount numeric,
    days_overdue integer,
    payment_status text
)
LANGUAGE sql STABLE STRICT SECURITY INVOKER
AS $$
    WITH paid AS (
        SELECT a.installment_id, SUM(a.amount) AS amount
        FROM public.payment_allocations AS a
        JOIN public.payments AS p ON p.payment_id = a.payment_id
        WHERE p.paid_at <= p_as_of
        GROUP BY a.installment_id
    ),
    balances AS (
        SELECT i.installment_id, i.loan_id, l.member_id,
               l.originating_branch_id AS branch_id, l.product_id,
               l.amortization_system::text AS amortization_system,
               i.installment_number, i.due_date,
               i.principal_amount, i.interest_amount,
               i.principal_amount + i.interest_amount AS installment_amount,
               COALESCE(paid.amount, 0::numeric) AS paid_amount,
               i.principal_amount + i.interest_amount
                   - COALESCE(paid.amount, 0::numeric) AS outstanding_amount
        FROM public.installments AS i
        JOIN public.loans AS l ON l.loan_id = i.loan_id
        LEFT JOIN paid ON paid.installment_id = i.installment_id
        WHERE l.contracted_at <= p_as_of AND isfinite(p_as_of)
    )
    SELECT p_as_of, b.installment_id, b.loan_id, b.member_id,
           b.branch_id, b.product_id, b.amortization_system,
           b.installment_number, b.due_date,
           b.principal_amount, b.interest_amount,
           b.installment_amount, b.paid_amount, b.outstanding_amount,
           CASE WHEN b.due_date < p_as_of THEN b.outstanding_amount ELSE 0::numeric END,
           CASE WHEN b.due_date < p_as_of THEN b.installment_amount ELSE 0::numeric END,
           CASE WHEN b.outstanding_amount > 0 AND b.due_date < p_as_of
                THEN p_as_of - b.due_date ELSE 0 END,
           CASE WHEN b.outstanding_amount = 0 THEN 'PAID'
                WHEN b.due_date < p_as_of THEN 'OVERDUE'
                WHEN b.due_date = p_as_of THEN 'DUE_TODAY'
                ELSE 'NOT_DUE' END
    FROM balances AS b;
$$;
COMMIT;
