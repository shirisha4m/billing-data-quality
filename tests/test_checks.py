"""Small hand-made cases for the checks that need judgement."""
import pandas as pd

from billing_dq.validate import check_duplicate_customers, check_postcodes, check_reading_sequence


def customers(*rows):
    return pd.DataFrame(rows, columns=["customer_id", "full_name", "postcode", "email"])


def test_near_identical_name_at_same_postcode_is_a_duplicate():
    df = customers(("C1", "Maria Walsh", "ZZ1 1AB", "m@example.com"), ("C2", "Maria Wlash", "ZZ1 1AB", None))
    assert [i["record_id"] for i in check_duplicate_customers(df)] == ["C2"]


def test_two_people_in_one_household_are_kept_apart():
    df = customers(("C1", "Anna Reid", "ZZ1 1AB", "anna@example.com"), ("C2", "Anne Reid", "ZZ1 1AB", "anne@example.com"))
    assert check_duplicate_customers(df) == []


def test_postcode_rules():
    df = customers(("C1", "A B", "ZZ1 1AB", None), ("C2", "A B", None, None), ("C3", "A B", "UNKNOWN", None))
    assert [i["check_name"] for i in check_postcodes(df)] == ["missing_postcode", "invalid_postcode"]


def flagged(values, units):
    months = [f"2026-0{i + 1}-01" for i in range(len(values))]
    readings = pd.DataFrame({"reading_id": [f"R{i}" for i in range(len(values))], "meter_id": "M1",
                             "reading_month": months, "reading": values})
    bills = pd.DataFrame({"meter_id": "M1", "bill_month": months[1:], "units": units})
    meters = pd.DataFrame({"meter_id": ["M1"], "customer_id": ["C1"]})
    return [i["record_id"] for i in check_reading_sequence(readings, meters, bills)]


def test_reading_too_high_is_blamed_not_the_one_after_it():
    assert flagged([100, 110, 210, 130], [10, 10, 10]) == ["R2"]


def test_low_final_reading_is_settled_by_the_bills():
    assert flagged([100, 110, 120, 103], [10, 10, 10]) == ["R3"]


def test_steady_meter_is_not_flagged():
    assert flagged([100, 110, 110, 130], [10, 0, 20]) == []
