"""Create a synthetic billing dataset, then damage it in known ways.

Three folders are written:
  raw/     what the pipeline sees, errors included
  truth/   the same tables before any damage (used only for evaluation)
  seeded_errors.csv   one row per planted error (used only for evaluation)
"""
from pathlib import Path

import numpy as np
import pandas as pd

from .config import AS_OF, DUE_DAYS, FIRST_MONTH, LAST_MONTH, TARIFFS

FIRST = ("Anna Anne Arun Ben Beth Callum Carla Chen Dana Daniel Ella Ellen Farah Finn Grace Hana Harry "
         "Isla Ivan Jack Jan Jane Karen Kiran Leo Leah Maria Marie Maya Noah Nora Omar Owen Priya Rosa "
         "Rose Sam Sana Tara Tom Uma Vera Will Yusuf Zara").split()
LAST = ("Adams Baker Bell Clark Cole Dixon Evans Fisher Ford Grant Green Hall Hughes Iqbal James Khan "
        "Kaur Lewis Lopez Mason Moore Nair Novak Owens Patel Price Quinn Reid Rossi Shaw Singh Stone "
        "Tait Turner Usman Vance Walsh Ward Young Zhang").split()
LETTERS = list("ABDEFGHJLNPQRSTUWXYZ")

# Number of errors planted per type for the default 1,500 customers.
SEED_COUNTS = {
    "missing_postcode": 30, "invalid_postcode": 30, "duplicate_customer": 50,
    "orphan_meter": 20, "missing_reading": 80, "misread": 80,
    "duplicate_bill": 60, "missing_bill": 50, "tariff_miscalculation": 70,
    "bill_units_mismatch": 60, "duplicate_payment": 70, "orphan_payment": 60,
    "future_payment": 40, "balance_mismatch": 50,
}


def tariff_amount(units, tariff, month):
    """Charge for one month at the rate in force that month."""
    row = max((t for t in TARIFFS if t[0] == tariff and t[1] <= month), key=lambda t: t[1])
    return round((row[2] + units * row[3]) * (1 - row[4]), 2)


def _customers(rng, n, months):
    rows = []
    for i in range(n):
        first, last = rng.choice(FIRST), rng.choice(LAST)
        # ZZ is not a real postcode area, so no real address can appear.
        postcode = f"ZZ{rng.integers(1, 40)} {rng.integers(1, 10)}{''.join(rng.choice(LETTERS, 2))}"
        opened = 0 if rng.random() < 0.8 else int(rng.integers(1, 12))
        closed = int(rng.integers(opened + 4, len(months))) if rng.random() < 0.06 else None
        rows.append({
            "customer_id": f"C{i + 1:05d}", "full_name": f"{first} {last}", "postcode": postcode,
            "email": f"{first}.{last}{i + 1}@example.com".lower() if rng.random() < 0.85 else None,
            "region": rng.choice(["North", "East", "South", "West"], p=[.2, .25, .35, .2]),
            "tariff": "social" if rng.random() < 0.15 else "standard",
            "opened_month": months[opened], "closed_month": months[closed] if closed else None,
        })
    df = pd.DataFrame(rows)
    # Real households: same surname and postcode, different person. These must NOT be merged.
    for a in rng.choice(np.arange(0, n - 1, 2), n // 40, replace=False):
        df.loc[a + 1, "postcode"] = df.loc[a, "postcode"]
        surname = df.loc[a, "full_name"].split()[1]
        first = rng.choice([f for f in FIRST if f != df.loc[a, "full_name"].split()[0]])
        df.loc[a + 1, "full_name"] = f"{first} {surname}"
        if pd.notna(df.loc[a + 1, "email"]):
            df.loc[a + 1, "email"] = f"{first}.{surname}{a + 2}@example.com".lower()
    return df


def build_truth(seed=42, n_customers=1500):
    """Return clean, internally consistent tables plus a list of genuine leaks."""
    rng = np.random.default_rng(seed)
    months = [d.strftime("%Y-%m-%d") for d in pd.date_range(FIRST_MONTH, LAST_MONTH, freq="MS")]
    customers = _customers(rng, n_customers, months)
    as_of = pd.Timestamp(AS_OF)
    meters, readings, bills, payments, leaks = [], [], [], [], []

    for i, c in enumerate(customers.itertuples()):
        meter_id = f"M{i + 1:05d}"
        meters.append({"meter_id": meter_id, "customer_id": c.customer_id})
        lo = months.index(c.opened_month)
        hi = months.index(c.closed_month) if pd.notna(c.closed_month) else len(months) - 1
        usage = rng.lognormal(2.3, 0.45)
        leak_at = int(rng.integers(lo + 1, hi + 1)) if rng.random() < 0.04 else None
        risk = 0.30 if c.tariff == "social" else 0.12
        payer = rng.choice(["direct_debit", "late", "struggling"], p=[0.62, 0.38 - risk, risk])
        value = int(rng.integers(150, 6000))
        for m in range(lo, hi + 1):
            month = months[m]
            if m > lo:
                season = 1.15 if month[5:7] in ("06", "07", "08") else 1.0
                units = int(round(usage * season * rng.lognormal(0, 0.22)))
                if m == leak_at:
                    units = int(units * rng.uniform(4, 9)) + 10
                    leaks.append(f"{meter_id}|{month}")
                value += units
                issue = pd.Timestamp(month) + pd.offsets.MonthEnd(0) - pd.Timedelta(days=int(rng.integers(0, 4)))
                due = issue + pd.Timedelta(days=DUE_DAYS)
                amount = tariff_amount(units, c.tariff, month)
                bill_id = f"B{len(bills) + 1:07d}"
                bills.append({"bill_id": bill_id, "customer_id": c.customer_id, "meter_id": meter_id,
                              "bill_month": month, "units": units, "amount": amount,
                              "issue_date": issue, "due_date": due})
                for when, part, method in _pay(rng, payer, issue, due, amount):
                    if when <= as_of:
                        payments.append({"payment_id": f"P{len(payments) + 1:07d}", "customer_id": c.customer_id,
                                         "bill_id": bill_id, "payment_date": when, "amount": part, "method": method})
            readings.append({"reading_id": f"R{len(readings) + 1:07d}", "meter_id": meter_id,
                             "reading_month": month, "reading": value})

    bills, payments = pd.DataFrame(bills), pd.DataFrame(payments)
    # The CRM posts most payments from the last two days late, so small timing gaps are normal.
    recent = payments.payment_date >= as_of - pd.Timedelta(days=1)
    posted = payments[~(recent & (rng.random(len(payments)) < 0.6))]
    balance = (bills.groupby("customer_id").amount.sum()
               .sub(posted.groupby("customer_id").amount.sum(), fill_value=0).round(2))
    crm = balance.rename("crm_balance").reset_index()
    for df, cols in ((bills, ["issue_date", "due_date"]), (payments, ["payment_date"])):
        for col in cols:
            df[col] = df[col].dt.strftime("%Y-%m-%d")
    return {"customers": customers, "meters": pd.DataFrame(meters), "readings": pd.DataFrame(readings),
            "bills": bills, "payments": payments, "crm_balances": crm}, leaks


def _pay(rng, payer, issue, due, amount):
    """Yield (date, amount, method) for one bill, depending on the kind of payer."""
    day = pd.Timedelta(days=1)
    if payer == "direct_debit":
        if rng.random() < 0.985:
            yield due, amount, "direct_debit"
        return
    method = str(rng.choice(["card", "bank_transfer", "cash"], p=[.6, .3, .1]))
    if payer == "late":
        if rng.random() > 0.93:
            return
        when = issue + day * int(5 + rng.exponential(28))
        if rng.random() < 0.06:  # genuine split: two equal payments a day apart at most
            half = round(amount / 2, 2)
            yield when, half, method
            yield when + day * int(rng.integers(0, 2)), round(amount - half, 2), method
        else:
            yield when, amount, method
    elif rng.random() < 0.55:
        share = 1 if rng.random() < 0.4 else rng.choice([.25, .5, .75])
        yield issue + day * int(15 + rng.exponential(45)), round(amount * share, 2), method


def _typo(rng, name):
    first, last = name.split()
    kind = rng.integers(0, 3)
    if kind == 0:
        return f"{first[0]} {last}"
    if kind == 1:
        k = int(rng.integers(1, len(last) - 1))
        last = last[:k] + last[k + 1] + last[k] + last[k + 2:]
    else:
        last = last + last[-1]
    return f"{first} {last}"


def _misread(rng, value):
    """Swap two neighbouring digits, or get one digit wrong."""
    digits = list(str(value))
    while True:
        d = digits.copy()
        k = int(rng.integers(0, len(d) - 1))
        if rng.random() < 0.5:
            d[k], d[k + 1] = d[k + 1], d[k]
        else:
            d[k] = str(rng.integers(0, 10))
        if d != digits:
            return int("".join(d))


def seed_errors(truth, seed=42):
    """Damage a copy of the truth. Returns (raw tables, ledger of planted errors)."""
    rng = np.random.default_rng(seed + 1000)
    raw = {k: v.copy() for k, v in truth.items()}
    scale = len(truth["customers"]) / 1500
    n = {k: max(3, round(v * scale)) for k, v in SEED_COUNTS.items()}
    ledger = []

    def log(kind, ids):
        ledger.extend({"error_type": kind, "record_id": r} for r in ids)

    def pick(df, *kinds):
        """Non-overlapping random row labels for each error type within one table."""
        idx = rng.choice(df.index, sum(n[k] for k in kinds), replace=False)
        return np.split(idx, np.cumsum([n[k] for k in kinds])[:-1])

    cust = raw["customers"]
    miss, bad, dup = pick(cust, "missing_postcode", "invalid_postcode", "duplicate_customer")
    log("missing_postcode", cust.loc[miss, "customer_id"])
    log("invalid_postcode", cust.loc[bad, "customer_id"])
    cust.loc[miss, "postcode"] = None
    cust.loc[bad, "postcode"] = [rng.choice([p.replace("ZZ", "Z2Z"), p[:-2], "UNKNOWN"]) for p in cust.loc[bad, "postcode"]]
    copies = cust.loc[dup].copy()
    copies["customer_id"] = [f"C9{i:04d}" for i in range(len(copies))]
    copies["full_name"] = [_typo(rng, x) for x in copies.full_name]
    copies.loc[rng.random(len(copies)) < 0.5, "email"] = None
    log("duplicate_customer", copies.customer_id)
    raw["customers"] = pd.concat([cust, copies], ignore_index=True)

    meters = raw["meters"]
    (orphan,) = pick(meters, "orphan_meter")
    log("orphan_meter", meters.loc[orphan, "meter_id"])
    meters.loc[orphan, "customer_id"] = [f"C8{i:04d}" for i in range(len(orphan))]

    rd = raw["readings"]
    gone, wrong = pick(rd, "missing_reading", "misread")
    log("missing_reading", rd.loc[gone, "meter_id"] + "|" + rd.loc[gone, "reading_month"])
    log("misread", rd.loc[wrong, "reading_id"])
    rd.loc[wrong, "reading"] = [_misread(rng, v) for v in rd.loc[wrong, "reading"]]
    raw["readings"] = rd.drop(gone)

    bills = raw["bills"]
    dup, gone, tariff, units = pick(bills, "duplicate_bill", "missing_bill", "tariff_miscalculation", "bill_units_mismatch")
    kind = truth["customers"].set_index("customer_id").tariff
    log("tariff_miscalculation", bills.loc[tariff, "bill_id"])
    for i in tariff:
        b = bills.loc[i]
        last_year = f"{int(b.bill_month[:4]) - 1}{b.bill_month[4:]}"
        stale = tariff_amount(b.units, kind[b.customer_id], max(last_year, "2024-04-01"))
        # Either last year's price was used, or the amount was keyed wrongly.
        bills.loc[i, "amount"] = stale if stale != b.amount and rng.random() < 0.5 else round(b.amount * rng.uniform(1.05, 1.6), 2)
    log("bill_units_mismatch", bills.loc[units, "bill_id"])
    for i in units:
        b = bills.loc[i]
        new = b.units * 10 if rng.random() < 0.3 else b.units + int(rng.integers(3, 25))
        new = new if new != b.units else b.units + 5
        bills.loc[i, ["units", "amount"]] = [new, tariff_amount(new, kind[b.customer_id], b.bill_month)]
    copies = bills.loc[dup].copy()
    copies["bill_id"] = [f"B8{i:06d}" for i in range(len(copies))]
    log("duplicate_bill", copies.bill_id)
    log("missing_bill", bills.loc[gone, "customer_id"] + "|" + bills.loc[gone, "bill_month"])
    raw["bills"] = pd.concat([bills.drop(gone), copies], ignore_index=True)

    pay = raw["payments"]
    dup, orphan, future = pick(pay, "duplicate_payment", "orphan_payment", "future_payment")
    copies = pay.loc[dup].copy()
    copies["payment_id"] = [f"P8{i:06d}" for i in range(len(copies))]
    shifted = pd.to_datetime(copies.payment_date) + pd.to_timedelta(rng.integers(0, 2, len(copies)), unit="D")
    copies["payment_date"] = shifted.clip(upper=pd.Timestamp(AS_OF)).dt.strftime("%Y-%m-%d")
    log("duplicate_payment", copies.payment_id)
    log("orphan_payment", pay.loc[orphan, "payment_id"])
    pay.loc[orphan, "bill_id"] = [f"B99{i:05d}" for i in range(len(orphan))]
    log("future_payment", pay.loc[future, "payment_id"])
    pay.loc[future, "payment_date"] = [f"{int(d[:4]) + 2}{d[4:]}" for d in pay.loc[future, "payment_date"]]
    pay = pd.concat([pay, copies], ignore_index=True)

    crm = raw["crm_balances"]
    (off,) = pick(crm, "balance_mismatch")
    log("balance_mismatch", crm.loc[off, "customer_id"])
    crm.loc[off, "crm_balance"] += (rng.choice([-1, 1], len(off)) * rng.lognormal(3, 0.9, len(off))).round(2)
    crm["crm_balance"] = crm.crm_balance.round(2)

    # Formatting noise: repairable without judgement, so it is fixed and not flagged.
    pay["amount"] = pay.amount.map("{:.2f}".format).astype(object)
    money = rng.random(len(pay)) < 0.02
    pay.loc[money, "amount"] = "£" + pay.loc[money, "amount"]
    slashes = rng.random(len(pay)) < 0.03
    pay.loc[slashes, "payment_date"] = pd.to_datetime(pay.loc[slashes, "payment_date"]).dt.strftime("%d/%m/%Y")
    raw["payments"] = pay
    return raw, pd.DataFrame(ledger)


def write_dataset(out_dir, seed=42, n_customers=1500):
    out = Path(out_dir)
    truth, leaks = build_truth(seed, n_customers)
    raw, ledger = seed_errors(truth, seed)
    for name, tables in (("truth", truth), ("raw", raw)):
        (out / name).mkdir(parents=True, exist_ok=True)
        for table, df in tables.items():
            df.to_csv(out / name / f"{table}.csv", index=False)
    ledger.to_csv(out / "seeded_errors.csv", index=False)
    pd.DataFrame({"record_id": leaks}).to_csv(out / "genuine_leaks.csv", index=False)
    return {k: len(v) for k, v in raw.items()}
