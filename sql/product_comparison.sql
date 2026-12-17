SELECT *
FROM product_indicators('2026-12-01')
ORDER BY overdue_ratio DESC NULLS LAST;