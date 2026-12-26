-- Metered usage far above the meter's own average: a possible leak. This is a customer care
-- referral and not a data error, so nothing is removed or corrected.
WITH base AS (
    SELECT u.*, AVG(units) OVER (PARTITION BY meter_id) AS mean_units, COUNT(*) OVER (PARTITION BY meter_id) AS n
    FROM v_usage u
)
SELECT 'high_usage' AS check_name, 'readings' AS table_name,
       b.meter_id || '|' || b.reading_month AS record_id, m.customer_id,
       b.units || ' units against a usual ' || ROUND((b.mean_units * b.n - b.units) / (b.n - 1), 1) AS detail,
       NULL AS suggested_value
FROM base b JOIN stg_meters m ON m.meter_id = b.meter_id
WHERE b.n >= 4 AND b.units >= 25
  AND b.units > 3 * (b.mean_units * b.n - b.units) / (b.n - 1);
