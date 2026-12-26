"""Python side of the pipeline: parse, standardise, and the checks SQL is poor at."""
import re
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path

import pandas as pd

from .config import NAME_SIMILARITY

TABLES = ["customers", "meters", "readings", "bills", "payments", "crm_balances"]
POSTCODE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2}$")


def issue(check, table, record_id, customer_id, detail):
    return {"check_name": check, "table_name": table, "record_id": record_id,
            "customer_id": customer_id, "detail": detail, "suggested_value": None}


def read_raw(raw_dir):
    return {t: pd.read_csv(Path(raw_dir) / f"{t}.csv", dtype={"amount": str}) for t in TABLES}


def standardise(raw):
    """Fix formatting only. Returns typed tables and a count of values repaired."""
    t = {k: v.copy() for k, v in raw.items()}
    pay = t["payments"]
    symbols = pay.amount.str.contains("[£,]", regex=True)
    slashes = pay.payment_date.str.contains("/")
    pay["amount"] = pd.to_numeric(pay.amount.str.replace("[£,]", "", regex=True))
    pay.loc[slashes, "payment_date"] = (pd.to_datetime(pay.loc[slashes, "payment_date"], format="%d/%m/%Y")
                                        .dt.strftime("%Y-%m-%d"))
    pd.to_datetime(pay.payment_date, format="%Y-%m-%d")  # fail loudly on any other format
    t["bills"]["amount"] = pd.to_numeric(t["bills"].amount)
    t["customers"]["postcode"] = t["customers"].postcode.str.strip().str.upper()
    return t, {"payment amounts with currency symbols": int(symbols.sum()),
               "payment dates in DD/MM/YYYY": int(slashes.sum())}


def check_postcodes(customers):
    out = []
    for c in customers.itertuples():
        if pd.isna(c.postcode):
            out.append(issue("missing_postcode", "customers", c.customer_id, c.customer_id, "postcode is empty"))
        elif not POSTCODE.match(c.postcode):
            out.append(issue("invalid_postcode", "customers", c.customer_id, c.customer_id, f"bad format: {c.postcode}"))
    return out


def check_duplicate_customers(customers):
    """Same email, or same postcode with a near-identical name and no conflicting email.

    Two different emails are taken as evidence of two people in one household.
    """
    found = {}
    for key in ("email", "postcode"):
        for _, group in customers.dropna(subset=[key]).groupby(key):
            for a, b in combinations(group.sort_values("customer_id").itertuples(), 2):
                if key == "postcode":
                    if pd.notna(a.email) and pd.notna(b.email):
                        continue
                    score = SequenceMatcher(None, a.full_name.lower(), b.full_name.lower()).ratio()
                    if score < NAME_SIMILARITY:
                        continue
                found.setdefault(b.customer_id, issue("duplicate_customer", "customers", b.customer_id, b.customer_id,
                                                      f"matches {a.customer_id} on {key}"))
    return list(found.values())


def check_reading_sequence(readings, meters, bills):
    """A meter cannot run backwards. When it does, decide which of the two readings is wrong."""
    owner = meters.set_index("meter_id").customer_id
    billed = bills.drop_duplicates(["meter_id", "bill_month"]).set_index(["meter_id", "bill_month"]).units.to_dict()
    out = []
    for meter, g in readings.sort_values("reading_month").groupby("meter_id"):
        values, ids, months, flagged = g.reading.tolist(), g.reading_id.tolist(), g.reading_month.tolist(), set()

        def agrees_with_bill(k):
            """True if usage between readings k-1 and k is exactly what was billed."""
            return 0 < k < len(values) and billed.get((meter, months[k])) == values[k] - values[k - 1]

        for i in range(1, len(values)):
            if values[i] >= values[i - 1] or ids[i - 1] in flagged:
                continue
            # The bills are independent evidence, so ask them first. Fall back on the neighbours.
            if agrees_with_bill(i - 1):
                bad = i
            elif agrees_with_bill(i + 1):
                bad = i - 1
            else:
                bad = max((i - 1, i), key=lambda k: _misfit(values, k))
            flagged.add(ids[bad])
            out.append(issue("misread", "readings", ids[bad], owner[meter], f"reading {values[bad]} breaks the sequence"))
    return out


def _misfit(values, k):
    """How far a reading sits outside the range set by its neighbours."""
    low = values[k - 1] if k > 0 else None
    high = values[k + 1] if k + 1 < len(values) else None
    if low is not None and high is not None and low <= high:
        return max(low - values[k], values[k] - high, 0)
    return 0


def run_python_checks(t):
    rows = (check_postcodes(t["customers"]) + check_duplicate_customers(t["customers"])
            + check_reading_sequence(t["readings"], t["meters"], t["bills"]))
    return pd.DataFrame(rows, columns=["check_name", "table_name", "record_id", "customer_id", "detail", "suggested_value"])
