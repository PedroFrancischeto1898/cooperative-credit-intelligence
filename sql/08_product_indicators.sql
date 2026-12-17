-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 08 | Q-06
-- PURPOSE: Compare descriptive financial indicators by credit product.
-- REQUIRES: 03 (and its prerequisites).
-- ============================================================================

-- One row per registered credit product, including products without loans.
-- Original contractual interest is not profit or actual interest received.
-- Ratios are fractions. No matured installments means NULL overdue ratio.
BEGIN;
CREATE FUNCTION public.product_indicators(p_as_of date)
RETURNS TABLE (
    reference_date date,
    product_id bigint,
    product_name text,
    loan_count bigint,
    borrower_count bigint,
    contracted_principal numeric,
    average_loan_amount numeric,
    contracted_interest numeric,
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
        SELECT s.product_id,
               COUNT(DISTINCT s.loan_id) AS loan_count,
               COUNT(DISTINCT s.member_id) AS borrower_count,
               SUM(s.principal_amount) AS contracted_principal,
               SUM(s.interest_amount) AS contracted_interest,
               SUM(s.installment_amount) AS contracted_installment_amount,
               SUM(s.paid_amount) AS paid_amount,
               SUM(s.outstanding_amount) AS outstanding_amount,
               SUM(s.matured_amount) AS matured_amount,
               SUM(s.overdue_amount) AS overdue_amount
        FROM public.installment_snapshot(p_as_of) AS s
        GROUP BY s.product_id
    )
    SELECT p_as_of, p.product_id, p.name::text,
           COALESCE(t.loan_count, 0::bigint),
           COALESCE(t.borrower_count, 0::bigint),
           COALESCE(t.contracted_principal, 0::numeric),
           t.contracted_principal / NULLIF(t.loan_count, 0),
           COALESCE(t.contracted_interest, 0::numeric),
           COALESCE(t.contracted_installment_amount, 0::numeric),
           COALESCE(t.paid_amount, 0::numeric),
           COALESCE(t.outstanding_amount, 0::numeric),
           COALESCE(t.matured_amount, 0::numeric),
           COALESCE(t.overdue_amount, 0::numeric),
           COALESCE(t.overdue_amount, 0::numeric) /
               NULLIF(COALESCE(t.matured_amount, 0::numeric), 0::numeric)
    FROM public.credit_products AS p
    LEFT JOIN totals AS t ON t.product_id = p.product_id
    WHERE isfinite(p_as_of);
$$;
COMMIT;
