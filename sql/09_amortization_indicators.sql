-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 09 | Q-07
-- PURPOSE: Compare observed financial indicators by amortization system.
-- REQUIRES: 01, 02 and 03.
-- ============================================================================

-- One row per system (SAC/PRICE), including systems with no contracts.
-- Aggregate installments to loan grain before averaging rates and terms.
-- Rates are fractions; averages are unweighted across eligible loans.
-- Original contractual interest is not profit. No causal or counterfactual comparison.
BEGIN;
CREATE FUNCTION public.amortization_indicators(p_as_of date)
RETURNS TABLE (
    reference_date date,
    amortization_system text,
    loan_count bigint,
    borrower_count bigint,
    contracted_principal numeric,
    average_loan_amount numeric,
    average_term_months numeric,
    average_monthly_interest_rate numeric,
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
    WITH systems(system_name) AS (
        VALUES ('SAC'::text), ('PRICE'::text)
    ),
    loan_totals AS (
        SELECT s.loan_id,
               SUM(s.principal_amount) AS principal,
               SUM(s.interest_amount) AS interest,
               SUM(s.installment_amount) AS scheduled,
               SUM(s.paid_amount) AS paid,
               SUM(s.outstanding_amount) AS outstanding,
               SUM(s.matured_amount) AS matured,
               SUM(s.overdue_amount) AS overdue
        FROM public.installment_snapshot(p_as_of) AS s
        GROUP BY s.loan_id
    ),
    totals AS (
        SELECT l.amortization_system::text AS system_name,
               COUNT(*) AS loan_count,
               COUNT(DISTINCT l.member_id) AS borrower_count,
               SUM(t.principal) AS principal,
               AVG(t.principal) AS average_principal,
               AVG(l.term_months) AS average_term,
               AVG(l.monthly_interest_rate) AS average_rate,
               SUM(t.interest) AS interest,
               SUM(t.scheduled) AS scheduled,
               SUM(t.paid) AS paid,
               SUM(t.outstanding) AS outstanding,
               SUM(t.matured) AS matured,
               SUM(t.overdue) AS overdue
        FROM loan_totals AS t
        JOIN public.loans AS l ON l.loan_id = t.loan_id
        GROUP BY l.amortization_system
    )
    SELECT p_as_of, s.system_name,
           COALESCE(t.loan_count, 0::bigint),
           COALESCE(t.borrower_count, 0::bigint),
           COALESCE(t.principal, 0::numeric),
           t.average_principal,
           t.average_term,
           t.average_rate,
           COALESCE(t.interest, 0::numeric),
           COALESCE(t.scheduled, 0::numeric),
           COALESCE(t.paid, 0::numeric),
           COALESCE(t.outstanding, 0::numeric),
           COALESCE(t.matured, 0::numeric),
           COALESCE(t.overdue, 0::numeric),
           COALESCE(t.overdue, 0::numeric) /
               NULLIF(COALESCE(t.matured, 0::numeric), 0::numeric)
    FROM systems AS s
    LEFT JOIN totals AS t ON t.system_name = s.system_name
    WHERE isfinite(p_as_of);
$$;
COMMIT;
