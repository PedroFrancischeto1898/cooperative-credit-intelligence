-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 09 | Q-07 (auxiliary query)
-- PURPOSE: Display descriptive indicators by SAC and Price.
-- REQUIRES: 09; populated synthetic data for portfolio results.
-- ============================================================================

SELECT *
FROM amortization_indicators('2026-12-01')
ORDER BY amortization_system;