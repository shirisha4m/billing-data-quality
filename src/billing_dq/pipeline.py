"""Load standardised tables into SQLite, run every check, build the clean tables."""
import sqlite3
from pathlib import Path

import pandas as pd

from .config import AS_OF, SQL_DIR, TARIFFS
from .validate import read_raw, run_python_checks, standardise


def run_pipeline(raw_dir, db_path=":memory:"):
    """Return an open connection holding staged tables, dq_issues, clean tables and reconciliation."""
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        Path(db_path).unlink(missing_ok=True)
    tables, repairs = standardise(read_raw(raw_dir))
    con = sqlite3.connect(db_path)
    for name, df in tables.items():
        df.to_sql(f"stg_{name}", con, index=False)
    con.executescript("""
        CREATE INDEX ix_bills ON stg_bills (customer_id, bill_month);
        CREATE INDEX ix_bill_id ON stg_bills (bill_id);
        CREATE INDEX ix_pay ON stg_payments (customer_id);
        CREATE INDEX ix_read ON stg_readings (meter_id, reading_month);
        CREATE TABLE dq_issues (check_name TEXT, table_name TEXT, record_id TEXT,
                                customer_id TEXT, detail TEXT, suggested_value REAL);
    """)
    pd.DataFrame(TARIFFS, columns=["tariff", "valid_from", "standing_charge", "unit_rate", "discount"]
                 ).to_sql("ref_tariffs", con, index=False)
    pd.DataFrame({"as_of": [AS_OF]}).to_sql("params", con, index=False)
    pd.DataFrame(sorted(repairs.items()), columns=["repair", "values_fixed"]).to_sql("repairs", con, index=False)
    run_python_checks(tables).to_sql("dq_issues", con, index=False, if_exists="append")

    con.executescript((SQL_DIR / "00_views.sql").read_text())
    # Order matters: later checks skip records that earlier ones have already explained.
    for path in sorted(SQL_DIR.glob("[01][0-9]_*.sql")):
        if path.name.startswith("00"):
            continue
        rows = con.execute(path.read_text()).fetchall()
        con.executemany("INSERT INTO dq_issues VALUES (?, ?, ?, ?, ?, ?)", rows)
    con.executescript((SQL_DIR / "20_clean_tables.sql").read_text())
    con.commit()
    return con
