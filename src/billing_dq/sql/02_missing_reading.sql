-- Months with a bill but no closing meter reading, plus gaps before the first bill.
SELECT 'missing_reading' AS check_name, 'readings' AS table_name,
       e.meter_id || '|' || e.month AS record_id, e.customer_id,
       'no reading for ' || e.month AS detail, NULL AS suggested_value
FROM (
    SELECT DISTINCT meter_id, customer_id, bill_month AS month FROM stg_bills
    UNION
    SELECT meter_id, customer_id, DATE(MIN(bill_month), '-1 month')
    FROM stg_bills GROUP BY meter_id, customer_id
) e
LEFT JOIN stg_readings r ON r.meter_id = e.meter_id AND r.reading_month = e.month
WHERE r.reading_id IS NULL;
