-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 05 | Q-03
-- PURPOSE: Classify overdue installments into five aging bands by originating branch.
-- REQUIRES: 03 (and its prerequisites).
-- ============================================================================

-- Q-03: five managerial aging bands, approved 2026-12-16.
-- One row per registered branch and band, including empty bands.
-- Share is a fraction of the branch's total overdue amount (NULL if zero).
BEGIN;
CREATE FUNCTION public.branch_aging(p_as_of date)
RETURNS TABLE (
    reference_date date,
    branch_id bigint,
    branch_code text,
    branch_name text,
    aging_order integer,
    aging_band text,
    overdue_installment_count bigint,
    overdue_amount numeric,
    overdue_share numeric
)
LANGUAGE sql STABLE STRICT SECURITY INVOKER
AS $$
    WITH bands(band_id, band_label) AS (
        VALUES (1, '1-30'), (2, '31-60'), (3, '61-90'),
               (4, '91-180'), (5, '181+')
    ),
    classified AS (
        SELECT s.branch_id, s.overdue_amount,
            CASE
                WHEN s.days_overdue <= 30 THEN 1
                WHEN s.days_overdue <= 60 THEN 2
                WHEN s.days_overdue <= 90 THEN 3
                WHEN s.days_overdue <= 180 THEN 4
                ELSE 5
            END AS band_id
        FROM public.installment_snapshot(p_as_of) AS s
        WHERE s.overdue_amount > 0 AND s.days_overdue > 0
    ),
    totals AS (
        SELECT c.branch_id, c.band_id,
               COUNT(*) AS installment_count,
               SUM(c.overdue_amount) AS amount
        FROM classified AS c
        GROUP BY c.branch_id, c.band_id
    ),
    complete_bands AS (
        SELECT b.branch_id, b.branch_code::text AS branch_code,
               b.name::text AS branch_name, f.band_id, f.band_label,
               COALESCE(t.installment_count, 0::bigint) AS installment_count,
               COALESCE(t.amount, 0::numeric) AS amount
        FROM public.branches AS b
        CROSS JOIN bands AS f
        LEFT JOIN totals AS t
            ON t.branch_id = b.branch_id AND t.band_id = f.band_id
        WHERE isfinite(p_as_of)
    )
    SELECT p_as_of, c.branch_id, c.branch_code, c.branch_name,
           c.band_id, c.band_label, c.installment_count, c.amount,
           c.amount / NULLIF(SUM(c.amount) OVER (PARTITION BY c.branch_id), 0::numeric)
    FROM complete_bands AS c;
$$;
COMMIT;
