-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 06 | Q-04 exploration (auxiliary)
-- PURPOSE: Order overdue borrowers by five independent collection criteria.
-- REQUIRES: 06; read-only.
-- ============================================================================

-- Ranking by amount
SELECT *
FROM collection_priorities('2026-12-01')
ORDER BY amount_rank, member_id;

-- Ranking by aging
SELECT *
FROM collection_priorities('2026-12-01')
ORDER BY age_rank, member_id;

-- Ranking by overdue installment count
SELECT *
FROM collection_priorities('2026-12-01')
ORDER BY overdue_installment_count DESC, member_id;

-- Ranking by overdue loan count
SELECT *
FROM collection_priorities('2026-12-01')
ORDER BY overdue_loan_count DESC, member_id;

-- Ranking by overdue ratio
SELECT *
FROM collection_priorities('2026-12-01')
ORDER BY overdue_ratio DESC NULLS LAST, member_id;