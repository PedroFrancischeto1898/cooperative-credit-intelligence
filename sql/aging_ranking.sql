SELECT *
FROM branch_aging('2026-12-01')
ORDER BY branch_code, aging_order;