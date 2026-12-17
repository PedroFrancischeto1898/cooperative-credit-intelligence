-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 05 | Q-03 exploration (auxiliary)
-- PURPOSE: List all aging bands by branch and band order.
-- REQUIRES: 05; read-only.
-- ============================================================================

SELECT *
FROM branch_aging('2026-12-01')
ORDER BY branch_code, aging_order;