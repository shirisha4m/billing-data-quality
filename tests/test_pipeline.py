"""End-to-end tests on a small generated dataset."""
import pandas as pd
import pytest

from billing_dq import evaluate, kpis
from billing_dq.generate import build_truth, tariff_amount, write_dataset
from billing_dq.pipeline import run_pipeline
from billing_dq.validate import read_raw, standardise


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    path = tmp_path_factory.mktemp("data")
    write_dataset(path, seed=7, n_customers=300)
    return path


@pytest.fixture(scope="module")
def con(data):
    con = run_pipeline(data / "raw")
    yield con
    con.close()


def test_same_seed_gives_same_data():
    a, _ = build_truth(seed=3, n_customers=40)
    b, _ = build_truth(seed=3, n_customers=40)
    for name in a:
        pd.testing.assert_frame_equal(a[name], b[name])


def test_undamaged_data_raises_no_errors(tmp_path, data):
    """Clean input must stay clean. high_usage is a referral, so it is allowed."""
    con = run_pipeline(data / "truth")
    names = {r[0] for r in con.execute("SELECT DISTINCT check_name FROM dq_issues")}
    assert names <= {"high_usage"}


def test_deterministic_checks_find_exactly_what_was_planted(con, data):
    d = evaluate.detection(con, data).set_index("check")
    exact = ["missing_postcode", "invalid_postcode", "orphan_meter", "missing_reading",
             "tariff_miscalculation", "duplicate_bill", "missing_bill", "future_payment"]
    assert (d.loc[exact, "missed"] == 0).all()
    assert (d.loc[exact, "false_alarms"] == 0).all()


def test_formatting_repairs_restore_the_true_values(data):
    raw, repairs = standardise(read_raw(data / "raw"))
    truth, _ = standardise(read_raw(data / "truth"))
    seeded = set(pd.read_csv(data / "seeded_errors.csv").record_id)
    both = raw["payments"].merge(truth["payments"], on="payment_id", suffixes=("", "_true"))
    both = both[~both.payment_id.isin(seeded)]
    assert all(v > 0 for v in repairs.values())
    assert (both.amount == both.amount_true).all()
    assert (both.payment_date == both.payment_date_true).all()


def test_every_correction_moves_the_bill_to_its_true_amount(con, data):
    bills = pd.read_sql("SELECT * FROM clean_bills WHERE amount <> raw_amount", con)
    truth = pd.read_csv(data / "truth" / "bills.csv")[["bill_id", "amount"]]
    both = bills.merge(truth, on="bill_id", suffixes=("", "_true"))
    assert len(both) > 0
    assert (both.amount - both.amount_true).abs().max() < 0.015


def test_cleaning_brings_total_billed_and_arrears_closer_to_truth(con, data):
    a = evaluate.kpi_accuracy(con, data).set_index("kpi")
    for kpi in ("total_billed", "overdue_arrears"):
        assert abs(a.loc[kpi, "cleaned_error"]) < abs(a.loc[kpi, "raw_error"])


def test_every_account_gets_one_reconciliation_status(con):
    r = pd.read_sql("SELECT * FROM reconciliation", con)
    assert r.customer_id.is_unique and len(r) == 300
    assert set(r.status) <= {"agrees", "payment in transit", "open data issue", "unexplained"}


def test_tariff_uses_the_price_in_force():
    assert tariff_amount(10, "standard", "2025-03-01") == 23.70
    assert tariff_amount(10, "standard", "2025-04-01") == 25.50
    assert tariff_amount(10, "social", "2025-04-01") == 12.75


def test_ageing_puts_debt_in_the_right_band():
    bills = pd.DataFrame({
        "bill_id": ["a", "b", "c"], "customer_id": ["x"] * 3, "bill_month": ["2026-05-01"] * 3,
        "amount": [100.0, 50.0, 20.0], "issue_date": ["2026-05-01"] * 3,
        "due_date": ["2026-05-31", "2026-05-30", "2026-07-10"]})   # 30 days, 31 days, not yet due
    payments = pd.DataFrame({"bill_id": ["a"], "payment_date": ["2026-06-01"], "amount": [40.0]})
    out = kpis.ageing(bills, payments).set_index("age_band").outstanding
    assert out["1-30 days"] == 60 and out["31-60 days"] == 50 and out.sum() == 110
