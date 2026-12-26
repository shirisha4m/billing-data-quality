-- Payments that quote a bill we do not hold. If the account also has a missing bill, that gap
-- is the likelier cause, so the payment is labelled as a consequence and not as a new error.
SELECT CASE WHEN EXISTS (SELECT 1 FROM dq_issues i
                         WHERE i.check_name = 'missing_bill' AND i.customer_id = p.customer_id)
            THEN 'payment_for_missing_bill' ELSE 'orphan_payment' END AS check_name,
       'payments' AS table_name, p.payment_id AS record_id, p.customer_id,
       'bill ' || p.bill_id || ' not found' AS detail, NULL AS suggested_value
FROM stg_payments p
LEFT JOIN stg_bills b ON b.bill_id = p.bill_id
WHERE b.bill_id IS NULL;
