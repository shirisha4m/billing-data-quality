-- Amount does not equal units x rate + standing charge at the price in force.
SELECT 'tariff_miscalculation' AS check_name, 'bills' AS table_name, bill_id AS record_id,
       customer_id, 'billed ' || amount || ', expected ' || expected_amount AS detail,
       expected_amount AS suggested_value
FROM v_bill_expected
WHERE ABS(amount - expected_amount) > 0.015;
