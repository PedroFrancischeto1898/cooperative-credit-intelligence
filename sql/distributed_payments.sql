-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 02 | Post-load inspection (auxiliary)
-- PURPOSE: Count payments allocated to more than one installment.
-- REQUIRES: 01, 02 and synthetic data generation; read-only.
-- ============================================================================

SELECT COUNT(*) AS distributed_payments
FROM (
	SELECT payment_id
	FROM payment_allocations
	GROUP BY payment_id
	HAVING COUNT(*) > 1
) AS distributed;