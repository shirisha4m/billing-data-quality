-- Build the months each account should have been billed for, then look for gaps.
WITH RECURSIVE expected(customer_id, month, last_month) AS (
    SELECT c.customer_id, DATE(c.opened_month, '+1 month'),
           COALESCE(c.closed_month, DATE((SELECT as_of FROM params), 'start of month'))
    FROM stg_customers c
    WHERE EXISTS (SELECT 1 FROM stg_bills b WHERE b.customer_id = c.customer_id)
    UNION ALL
    SELECT customer_id, DATE(month, '+1 month'), last_month FROM expected WHERE month < last_month
)
SELECT 'missing_bill' AS check_name, 'bills' AS table_name,
       e.customer_id || '|' || e.month AS record_id, e.customer_id,
       'no bill for ' || e.month AS detail, NULL AS suggested_value
FROM expected e
LEFT JOIN stg_bills b ON b.customer_id = e.customer_id AND b.bill_month = e.month
WHERE b.bill_id IS NULL;
