-- A misread that still leaves the meter running forwards. It shows up as two neighbouring
-- bills that disagree with the readings by the same amount in opposite directions.
WITH gap AS (
    SELECT u.reading_id, b.customer_id, b.meter_id, b.bill_month, b.units - u.units AS diff
    FROM stg_bills b
    JOIN v_usage u ON u.meter_id = b.meter_id AND u.reading_month = b.bill_month
    WHERE b.bill_id NOT IN (SELECT record_id FROM dq_issues WHERE check_name = 'duplicate_bill')
)
SELECT 'misread' AS check_name, 'readings' AS table_name, g.reading_id AS record_id, g.customer_id,
       'two bills disagree with this reading by ' || ABS(g.diff) || ' units' AS detail, NULL AS suggested_value
FROM gap g
JOIN gap nxt ON nxt.meter_id = g.meter_id AND nxt.bill_month = DATE(g.bill_month, '+1 month')
WHERE g.diff <> 0 AND g.diff = -nxt.diff;
