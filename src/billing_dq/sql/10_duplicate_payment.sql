-- Same bill, amount and method within a day, AND the bill ends up overpaid.
-- The second condition protects customers who split a bill into two equal payments.
WITH corrected AS (
    SELECT b.bill_id, COALESCE(MAX(i.suggested_value), b.amount) AS amount
    FROM stg_bills b
    LEFT JOIN dq_issues i ON i.table_name = 'bills' AND i.record_id = b.bill_id
    GROUP BY b.bill_id, b.amount
),
seen AS (
    SELECT p.*,
           LAG(payment_date) OVER (PARTITION BY bill_id, amount, method ORDER BY payment_date, payment_id) AS previous_date,
           SUM(amount) OVER (PARTITION BY bill_id ORDER BY payment_date, payment_id) AS paid_so_far
    FROM stg_payments p
)
SELECT 'duplicate_payment' AS check_name, 'payments' AS table_name, s.payment_id AS record_id,
       s.customer_id, 'repeats a payment on ' || s.previous_date AS detail, NULL AS suggested_value
FROM seen s
JOIN corrected c ON c.bill_id = s.bill_id
WHERE JULIANDAY(s.payment_date) - JULIANDAY(s.previous_date) <= 1
  AND s.paid_so_far > c.amount + 0.01;
