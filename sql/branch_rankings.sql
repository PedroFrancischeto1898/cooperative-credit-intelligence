-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 04 | Q-02 exploration (auxiliary)
-- PURPOSE: Order branch indicators by overdue ratio, overdue amount and outstanding amount.
-- REQUIRES: 04; read-only.
-- ============================================================================

-- Q-02: Branch financial rankings

-- Ranking by overdue ratio
SELECT *
FROM branch_indicators('2026-12-01')
ORDER BY overdue_ratio DESC NULLS LAST;

-- Ranking by overdue amount
SELECT *
FROM branch_indicators('2026-12-01')
ORDER BY overdue_amount DESC;

-- Ranking by total outstanding amount
SELECT *
FROM branch_indicators('2026-12-01')
ORDER BY outstanding_amount DESC;