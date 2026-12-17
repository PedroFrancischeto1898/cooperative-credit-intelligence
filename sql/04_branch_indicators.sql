-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 04 | Q-02
-- PURPOSE: Aggregate financial indicators by originating branch.
-- REQUIRES: 03 (and its prerequisites).
-- ============================================================================

-- Q-02: one row per registered branch, using Q-01 as the financial source.
-- Historical amounts follow the originating branch, not the member's current branch.
-- Branch catalog has no creation date; inactive branches are retained with zero totals.
-- Rates are fractions, not percentages. No matured installments means NULL rate.
BEGIN;
CREATE FUNCTION public.branch_indicators(p_as_of date)
RETURNS TABLE (
    reference_date date,
    branch_id bigint,
    branch_code text,
    branch_name text,
    loan_count bigint,
    borrower_count bigint,
    contracted_principal numeric,
    contracted_installment_amount numeric,
    paid_amount numeric,
    outstanding_amount numeric,
    matured_amount numeric,
    overdue_amount numeric,
    overdue_ratio numeric
)
LANGUAGE sql STABLE STRICT SECURITY INVOKER
AS $$
    WITH totals AS (
        SELECT s.branch_id,
               COUNT(DISTINCT s.loan_id) AS loan_count,
               COUNT(DISTINCT s.member_id) AS borrower_count,
               SUM(s.principal_amount) AS contracted_principal,
               SUM(s.installment_amount) AS contracted_installment_amount,
               SUM(s.paid_amount) AS paid_amount,
               SUM(s.outstanding_amount) AS outstanding_amount,
               SUM(s.matured_amount) AS matured_amount,
               SUM(s.overdue_amount) AS overdue_amount
        FROM public.installment_snapshot(p_as_of) AS s
        GROUP BY s.branch_id
    )
    SELECT p_as_of, b.branch_id, b.branch_code::text, b.name::text,
           COALESCE(t.loan_count, 0::bigint),
           COALESCE(t.borrower_count, 0::bigint),
           COALESCE(t.contracted_principal, 0::numeric),
           COALESCE(t.contracted_installment_amount, 0::numeric),
           COALESCE(t.paid_amount, 0::numeric),
           COALESCE(t.outstanding_amount, 0::numeric),
           COALESCE(t.matured_amount, 0::numeric),
           COALESCE(t.overdue_amount, 0::numeric),
           COALESCE(t.overdue_amount, 0::numeric) /
               NULLIF(COALESCE(t.matured_amount, 0::numeric), 0::numeric)
    FROM public.branches AS b
    LEFT JOIN totals AS t ON t.branch_id = b.branch_id
    WHERE isfinite(p_as_of);
$$;
COMMIT;
