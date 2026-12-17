-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 10 | Q-08
-- PURPOSE: Project remaining contractual receipts and aggregate historical actual receipts by month.
-- REQUIRES: 03 (and its prerequisites); 08 and 09 are reserved for Q-06 and Q-07.
-- ============================================================================

-- Q-08: contractual receivables of loans existing at the reference date.
-- OVERDUE and DUE_TODAY are separate undated buckets (month_start NULL).
-- FUTURE uses the original due month, including the remainder of the cutoff month.
-- Scheduled principal/interest are ORIGINAL components, not unpaid components.
-- Payments have no principal/interest allocation rule. No forecast of recovery.
BEGIN;

CREATE FUNCTION public.contractual_receivables(p_as_of date)
RETURNS TABLE (
    reference_date date,
    branch_id bigint,
    branch_code text,
    period_type text,
    month_start date,
    installment_count bigint,
    open_installment_count bigint,
    scheduled_principal numeric,
    scheduled_interest numeric,
    scheduled_amount numeric,
    paid_amount numeric,
    remaining_amount numeric
)
LANGUAGE sql STABLE STRICT SECURITY INVOKER
AS $$
    WITH snapshot AS (
        SELECT * FROM public.installment_snapshot(p_as_of)
    ),
    classified AS (
        SELECT s.*,
               CASE WHEN s.due_date < p_as_of THEN 'OVERDUE'
                    WHEN s.due_date = p_as_of THEN 'DUE_TODAY'
                    ELSE 'FUTURE' END AS bucket,
               CASE WHEN s.due_date > p_as_of
                    THEN date_trunc('month',s.due_date::timestamp)::date
                    ELSE NULL::date END AS due_month
        FROM snapshot AS s
    ),
    periods AS (
        SELECT 'OVERDUE'::text AS bucket, NULL::date AS due_month
        UNION ALL
        SELECT 'DUE_TODAY', NULL::date
        UNION ALL
        SELECT 'FUTURE', g.month_value::date
        FROM generate_series(
            CASE WHEN isfinite(p_as_of)
                 THEN date_trunc('month',(p_as_of+1)::timestamp) END,
            (SELECT date_trunc('month',max(s.due_date)::timestamp)
             FROM snapshot AS s WHERE s.due_date>p_as_of),
            interval '1 month'
        ) AS g(month_value)
    ),
    totals AS (
        SELECT c.branch_id,c.bucket,c.due_month,
               count(*) AS n,
               count(*) FILTER (WHERE c.outstanding_amount>0) AS open_n,
               sum(c.principal_amount) AS principal,
               sum(c.interest_amount) AS interest,
               sum(c.installment_amount) AS scheduled,
               sum(c.paid_amount) AS paid,
               sum(c.outstanding_amount) AS remaining
        FROM classified AS c
        GROUP BY c.branch_id,c.bucket,c.due_month
    )
    SELECT p_as_of,b.branch_id,b.branch_code::text,p.bucket,p.due_month,
           coalesce(t.n,0::bigint),coalesce(t.open_n,0::bigint),
           coalesce(t.principal,0::numeric),coalesce(t.interest,0::numeric),
           coalesce(t.scheduled,0::numeric),coalesce(t.paid,0::numeric),
           coalesce(t.remaining,0::numeric)
    FROM public.branches AS b
    CROSS JOIN periods AS p
    LEFT JOIN totals AS t ON t.branch_id=b.branch_id AND t.bucket=p.bucket
                          AND t.due_month IS NOT DISTINCT FROM p.due_month
    WHERE isfinite(p_as_of);
$$;

-- Actual receipts follow payment date and the originating branch of each allocation.
-- A single payment distributed across loans is not counted twice in money totals.
CREATE FUNCTION public.monthly_receipts(p_start date,p_as_of date)
RETURNS TABLE (
    reference_date date,
    month_start date,
    branch_id bigint,
    branch_code text,
    received_amount numeric,
    is_complete_month boolean
)
LANGUAGE sql STABLE STRICT SECURITY INVOKER
AS $$
    WITH months AS (
        SELECT g.month_value::date AS due_month
        FROM generate_series(
            CASE WHEN isfinite(p_start) AND isfinite(p_as_of) AND p_start<=p_as_of
                 THEN date_trunc('month',p_start::timestamp) END,
            CASE WHEN isfinite(p_start) AND isfinite(p_as_of) AND p_start<=p_as_of
                 THEN date_trunc('month',p_as_of::timestamp) END,
            interval '1 month'
        ) AS g(month_value)
    ),
    totals AS (
        SELECT date_trunc('month',p.paid_at::timestamp)::date AS paid_month,
               l.originating_branch_id AS branch_id,
               sum(a.amount) AS received
        FROM public.payments AS p
        JOIN public.payment_allocations AS a ON a.payment_id=p.payment_id
        JOIN public.installments AS i ON i.installment_id=a.installment_id
        JOIN public.loans AS l ON l.loan_id=i.loan_id
        WHERE p.paid_at BETWEEN p_start AND p_as_of
        GROUP BY 1,2
    )
    SELECT p_as_of,m.due_month,b.branch_id,b.branch_code::text,
           coalesce(t.received,0::numeric),
           m.due_month>=p_start AND
              (m.due_month+interval '1 month'-interval '1 day')::date<=p_as_of
    FROM months AS m
    CROSS JOIN public.branches AS b
    LEFT JOIN totals AS t ON t.paid_month=m.due_month AND t.branch_id=b.branch_id;
$$;
COMMIT;
