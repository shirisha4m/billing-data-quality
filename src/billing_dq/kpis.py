"""Collections KPIs. The same functions run on raw, cleaned and true data."""
import pandas as pd

from .config import AS_OF

AGE_BANDS = ["1-30 days", "31-60 days", "61-90 days", "91-180 days", "Over 180 days"]


def bill_balances(bills, payments):
    """One row per bill with cash allocated by bill reference."""
    as_of = pd.Timestamp(AS_OF)
    pay = payments[pd.to_datetime(payments.payment_date) <= as_of]
    b = bills[["bill_id", "customer_id", "bill_month", "amount", "issue_date", "due_date"]].copy()
    b["paid"] = b.bill_id.map(pay.groupby("bill_id").amount.sum()).fillna(0.0)
    b["outstanding"] = (b.amount - b.paid).clip(lower=0).round(2)
    b["days_overdue"] = (as_of - pd.to_datetime(b.due_date)).dt.days
    return b


def headline(bills, payments):
    b = bill_balances(bills, payments)
    due = b[b.days_overdue > 0]
    cash = payments.loc[pd.to_datetime(payments.payment_date) <= pd.Timestamp(AS_OF), "amount"].sum()
    return {"total_billed": round(b.amount.sum(), 2), "cash_collected": round(cash, 2),
            "overdue_arrears": round(due.outstanding.sum(), 2),
            "collection_rate_pct": round(100 * (1 - due.outstanding.sum() / due.amount.sum()), 2)}


def ageing(bills, payments):
    b = bill_balances(bills, payments)
    b = b[(b.days_overdue > 0) & (b.outstanding > 0)]
    band = pd.cut(b.days_overdue, [0, 30, 60, 90, 180, 10_000], labels=AGE_BANDS)
    out = b.groupby(band, observed=False).agg(outstanding=("outstanding", "sum"), bills=("bill_id", "size"))
    return out.round(2).rename_axis("age_band").reset_index()


def collected_within_60_days(bills, payments, customers):
    """Share of each month's billing paid within 60 days of issue, by tariff.

    Months without a full 60 days of follow-up are left out, so the line has no false dip.
    """
    b = bills.merge(customers[["customer_id", "tariff"]], on="customer_id")
    issue = pd.to_datetime(b.set_index("bill_id").issue_date)
    lag = (pd.to_datetime(payments.payment_date) - payments.bill_id.map(issue)).dt.days
    b["paid_60"] = b.bill_id.map(payments[lag <= 60].groupby("bill_id").amount.sum()).fillna(0.0)
    b["paid_60"] = b[["paid_60", "amount"]].min(axis=1)
    latest = pd.to_datetime(b.issue_date).groupby(b.bill_month).transform("max")
    b = b[latest + pd.Timedelta(days=60) <= pd.Timestamp(AS_OF)]
    g = b.groupby(["bill_month", "tariff"])[["amount", "paid_60"]].sum()
    return (100 * g.paid_60 / g.amount).round(2).unstack().reset_index()
