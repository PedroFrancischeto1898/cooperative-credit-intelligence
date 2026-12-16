SELECT COUNT(*) AS distributed_payments
FROM (
	SELECT payment_id
	FROM payment_allocations
	GROUP BY payment_id
	HAVING COUNT(*) > 1
) AS distributed;