-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 06 | Q-04
-- PURPOSE: Aggregate overdue borrowers and assign independent amount and age ranks.
-- REQUIRES: 03 (and its prerequisites).
-- ============================================================================

-- Q-04: one row per borrower with a positive overdue balance.
-- Aggregate the entire eligible portfolio before filtering overdue borrowers.
-- Current branch is operational contact context, not historical loan origin.
-- Independent ranks are descriptive, not a recovery forecast or composite score.
BEGIN;
CREATE FUNCTION public.collection_priorities(p_as_of date)
RETURNS TABLE (
    reference_date date,
    member_id bigint,
    segment text,
    current_branch_id bigint,
    current_branch_code text,
    loan_count bigint,
    overdue_loan_count bigint,
    overdue_installment_count bigint,
    outstanding_amount numeric,
    matured_amount numeric,
    overdue_amount numeric,
    overdue_ratio numeric,
    max_days_overdue integer,
    amount_rank bigint,
    age_rank bigint
)
LANGUAGE sql STABLE STRICT SECURITY INVOKER
AS $$
    WITH totals AS (
        SELECT s.member_id,
               COUNT(DISTINCT s.loan_id) AS loan_count,
               COUNT(DISTINCT s.loan_id)
                   FILTER (WHERE s.overdue_amount > 0) AS overdue_loan_count,
               COUNT(*) FILTER (WHERE s.overdue_amount > 0)
                   AS overdue_installment_count,
               SUM(s.outstanding_amount) AS outstanding_amount,
               SUM(s.matured_amount) AS matured_amount,
               SUM(s.overdue_amount) AS overdue_amount,
               MAX(s.days_overdue) AS max_days_overdue
        FROM public.installment_snapshot(p_as_of) AS s
        GROUP BY s.member_id
        HAVING SUM(s.overdue_amount) > 0
    )
    SELECT p_as_of, t.member_id, m.segment::text,
           m.current_branch_id, b.branch_code::text,
           t.loan_count, t.overdue_loan_count, t.overdue_installment_count,
           t.outstanding_amount, t.matured_amount, t.overdue_amount,
           t.overdue_amount / NULLIF(t.matured_amount, 0::numeric),
           t.max_days_overdue,
           RANK() OVER (ORDER BY t.overdue_amount DESC),
           RANK() OVER (ORDER BY t.max_days_overdue DESC)
    FROM totals AS t
    JOIN public.members AS m ON m.member_id = t.member_id
    JOIN public.branches AS b ON b.branch_id = m.current_branch_id;
$$;
COMMIT;
