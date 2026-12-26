-- Tables used for reporting. Raw values are kept beside any corrected value.
CREATE INDEX ix_issue_record ON dq_issues (record_id);
CREATE INDEX ix_issue_customer ON dq_issues (customer_id);

CREATE TABLE clean_bills AS
SELECT b.bill_id, b.customer_id, b.meter_id, b.bill_month, b.units, b.issue_date, b.due_date,
       b.amount AS raw_amount,
       COALESCE((SELECT MAX(suggested_value) FROM dq_issues i
                 WHERE i.table_name = 'bills' AND i.record_id = b.bill_id), b.amount) AS amount
FROM stg_bills b
WHERE b.bill_id NOT IN (SELECT record_id FROM dq_issues WHERE check_name = 'duplicate_bill');

CREATE TABLE clean_payments AS
SELECT * FROM stg_payments
WHERE payment_id NOT IN (SELECT record_id FROM dq_issues
                         WHERE check_name IN ('duplicate_payment', 'future_payment'));

CREATE INDEX ix_clean_bills ON clean_bills (customer_id);
CREATE INDEX ix_clean_payments ON clean_payments (customer_id);

-- One row per account: does our ledger agree with the CRM balance, and if not, do we know why?
CREATE TABLE reconciliation AS
WITH ledger AS (
    SELECT r.customer_id, r.crm_balance,
           ROUND(COALESCE((SELECT SUM(amount) FROM clean_bills b WHERE b.customer_id = r.customer_id), 0)
               - COALESCE((SELECT SUM(amount) FROM clean_payments p WHERE p.customer_id = r.customer_id), 0), 2) AS ledger_balance,
           -- payments the CRM may not have posted yet
           COALESCE((SELECT SUM(amount) FROM clean_payments p WHERE p.customer_id = r.customer_id
                     AND p.payment_date >= DATE((SELECT as_of FROM params), '-1 day')), 0) AS recent_cash,
           EXISTS (SELECT 1 FROM dq_issues i WHERE i.customer_id = r.customer_id
                   AND (i.check_name IN ('missing_bill', 'future_payment')
                        OR (i.check_name = 'bill_units_mismatch' AND i.suggested_value IS NULL))) AS known_issue
    FROM stg_crm_balances r
)
SELECT customer_id, crm_balance, ledger_balance, ROUND(crm_balance - ledger_balance, 2) AS difference,
       CASE WHEN ABS(crm_balance - ledger_balance) < 0.015 THEN 'agrees'
            WHEN recent_cash > 0 AND ABS(crm_balance - ledger_balance - recent_cash) < 0.015 THEN 'payment in transit'
            WHEN known_issue THEN 'open data issue'
            ELSE 'unexplained' END AS status
FROM ledger;

INSERT INTO dq_issues (check_name, table_name, record_id, customer_id, detail, suggested_value)
SELECT 'balance_mismatch', 'crm_balances', customer_id, customer_id,
       'CRM differs from ledger by ' || difference, NULL
FROM reconciliation WHERE status = 'unexplained';
