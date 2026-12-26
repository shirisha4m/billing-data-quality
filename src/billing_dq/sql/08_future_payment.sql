-- Payments dated after the reporting date.
SELECT 'future_payment' AS check_name, 'payments' AS table_name, payment_id AS record_id,
       customer_id, 'dated ' || payment_date AS detail, NULL AS suggested_value
FROM stg_payments
WHERE payment_date > (SELECT as_of FROM params);
