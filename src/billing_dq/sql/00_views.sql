-- Bills next to the charge the tariff table says they should carry.
CREATE VIEW v_bill_expected AS
SELECT b.*,
       ROUND((t.standing_charge + b.units * t.unit_rate) * (1 - t.discount), 2) AS expected_amount,
       t.standing_charge, t.unit_rate, t.discount
FROM stg_bills b
JOIN stg_customers c ON c.customer_id = b.customer_id
JOIN ref_tariffs t   ON t.tariff = c.tariff
 AND t.valid_from = (SELECT MAX(valid_from) FROM ref_tariffs
                     WHERE tariff = c.tariff AND valid_from <= b.bill_month);

-- Usage from meter readings. Only months with two usable readings in a row appear.
CREATE VIEW v_usage AS
WITH usable AS (
    SELECT * FROM stg_readings
    WHERE reading_id NOT IN (SELECT record_id FROM dq_issues WHERE check_name = 'misread')
),
paired AS (
    SELECT meter_id, reading_id, reading_month, reading,
           LAG(reading)       OVER w AS previous_reading,
           LAG(reading_month) OVER w AS previous_month
    FROM usable
    WINDOW w AS (PARTITION BY meter_id ORDER BY reading_month)
)
SELECT meter_id, reading_id, reading_month, reading - previous_reading AS units
FROM paired
WHERE previous_month = DATE(reading_month, '-1 month');
