-- Meters linked to a customer that does not exist.
SELECT 'orphan_meter' AS check_name, 'meters' AS table_name, m.meter_id AS record_id,
       m.customer_id, 'customer not found' AS detail, NULL AS suggested_value
FROM stg_meters m
LEFT JOIN stg_customers c ON c.customer_id = m.customer_id
WHERE c.customer_id IS NULL;
