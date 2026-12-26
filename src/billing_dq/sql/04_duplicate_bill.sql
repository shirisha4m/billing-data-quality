-- More than one bill for the same account and month. The first one issued is kept.
SELECT 'duplicate_bill' AS check_name, 'bills' AS table_name, bill_id AS record_id,
       customer_id, 'repeat bill for ' || bill_month AS detail, NULL AS suggested_value
FROM (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY customer_id, bill_month ORDER BY issue_date, bill_id) AS n
    FROM stg_bills
)
WHERE n > 1;
