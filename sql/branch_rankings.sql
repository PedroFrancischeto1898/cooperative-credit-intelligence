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