-- Billed units differ from metered usage. A corrected amount is suggested only when the
-- months on both sides agree. Otherwise the opening or closing reading may be what is wrong,
-- and "correcting" the bill would add an error.
WITH gap AS (
    SELECT b.*, u.units AS metered, b.units - u.units AS diff
    FROM v_bill_expected b
    JOIN v_usage u ON u.meter_id = b.meter_id AND u.reading_month = b.bill_month
    WHERE b.bill_id NOT IN (SELECT record_id FROM dq_issues WHERE check_name = 'duplicate_bill')
)
SELECT 'bill_units_mismatch' AS check_name, 'bills' AS table_name, g.bill_id AS record_id, g.customer_id,
       'billed ' || g.units || ' units, meter shows ' || g.metered AS detail,
       CASE WHEN prv.diff = 0 AND nxt.diff = 0
            THEN ROUND((g.standing_charge + g.metered * g.unit_rate) * (1 - g.discount), 2) END AS suggested_value
FROM gap g
LEFT JOIN gap prv ON prv.meter_id = g.meter_id AND prv.bill_month = DATE(g.bill_month, '-1 month')
LEFT JOIN gap nxt ON nxt.meter_id = g.meter_id AND nxt.bill_month = DATE(g.bill_month, '+1 month')
WHERE g.diff <> 0;
