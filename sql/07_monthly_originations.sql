-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 07 | Q-05
-- PURPOSE: Aggregate new loan counts and principal by calendar month and originating branch.
-- REQUIRES: 01; synthetic data needed for populated portfolio results.
-- ============================================================================

-- Q-05: one row per registered branch and calendar month.
-- Explicit inclusive date interval; partial months must not be compared as full months.
-- Zero-activity months are retained. No installment join: each loan counts once.
BEGIN;
CREATE FUNCTION public.monthly_originations(p_start date, p_as_of date)
RETURNS TABLE (
    reference_date date,
    month_start date,
    branch_id bigint,
    branch_code text,
    branch_name text,
    loan_count bigint,
    borrower_count bigint,
    granted_principal numeric,
    average_loan_amount numeric,
    is_complete_month boolean
)
LANGUAGE sql STABLE STRICT SECURITY INVOKER
AS $$
    WITH months AS (
        SELECT g.month_value::date AS month_start
        FROM generate_series(
            CASE WHEN isfinite(p_start) AND isfinite(p_as_of) AND p_start<=p_as_of
                 THEN date_trunc('month',p_start::timestamp) END,
            CASE WHEN isfinite(p_start) AND isfinite(p_as_of) AND p_start<=p_as_of
                 THEN date_trunc('month',p_as_of::timestamp) END,
            interval '1 month'
        ) AS g(month_value)
    ),
    totals AS (
        SELECT date_trunc('month',l.contracted_at::timestamp)::date AS month_start,
               l.originating_branch_id AS branch_id,
               COUNT(*) AS loan_count,
               COUNT(DISTINCT l.member_id) AS borrower_count,
               SUM(l.principal_amount) AS principal
        FROM public.loans AS l
        WHERE l.contracted_at BETWEEN p_start AND p_as_of
        GROUP BY 1,2
    )
    SELECT p_as_of, m.month_start, b.branch_id, b.branch_code::text, b.name::text,
           COALESCE(t.loan_count,0::bigint),
           COALESCE(t.borrower_count,0::bigint),
           COALESCE(t.principal,0::numeric),
           t.principal/NULLIF(t.loan_count,0),
           m.month_start>=p_start AND
               (m.month_start+interval '1 month'-interval '1 day')::date<=p_as_of
    FROM months AS m
    CROSS JOIN public.branches AS b
    LEFT JOIN totals AS t ON t.month_start=m.month_start AND t.branch_id=b.branch_id;
$$;
COMMIT;
