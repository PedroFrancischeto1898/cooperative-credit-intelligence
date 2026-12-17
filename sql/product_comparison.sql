-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 08 | Q-06 (auxiliary query)
-- PURPOSE: Rank credit products by overdue ratio at the synthetic cutoff.
-- REQUIRES: 08; populated synthetic data for portfolio results.
-- ============================================================================

SELECT *
FROM product_indicators('2026-12-01')
ORDER BY overdue_ratio DESC NULLS LAST;