"""Command line entry point: python -m billing_dq {run,stability}"""
import argparse
import os
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from . import charts, evaluate, kpis
from .generate import write_dataset
from .pipeline import run_pipeline


def run(args):
    data, reports = Path(args.data), Path(args.reports)
    reports.mkdir(parents=True, exist_ok=True)
    sizes = write_dataset(data, args.seed, args.customers)
    print("Generated:", ", ".join(f"{v:,} {k}" for k, v in sizes.items()))
    con = run_pipeline(data / "raw", str(data / "billing.db"))

    def read(sql):
        return pd.read_sql(sql, con)

    bills, payments, customers = read("SELECT * FROM clean_bills"), read("SELECT * FROM clean_payments"), read("SELECT * FROM stg_customers")
    summary = read("SELECT check_name, COUNT(*) AS records FROM dq_issues GROUP BY check_name ORDER BY records DESC")
    accuracy = evaluate.kpi_accuracy(con, data)
    ageing, rates = kpis.ageing(bills, payments), kpis.collected_within_60_days(bills, payments, customers)
    outputs = {
        "issues_summary": summary, "issues": read("SELECT * FROM dq_issues ORDER BY check_name, record_id"),
        "reconciliation_summary": read("SELECT status, COUNT(*) AS accounts, ROUND(SUM(ABS(difference)), 2) AS "
                                       "absolute_difference FROM reconciliation GROUP BY status ORDER BY accounts DESC"),
        "detection": evaluate.detection(con, data), "kpi_accuracy": accuracy, "arrears_ageing": ageing,
        "collected_within_60_days": rates, "format_repairs": read("SELECT * FROM repairs"),
    }
    for name, df in outputs.items():
        df.to_csv(reports / f"{name}.csv", index=False)
    # Clean tables for a BI tool such as Power BI.
    clean = data / "clean"
    clean.mkdir(exist_ok=True)
    for name, df in (("bills", bills), ("payments", payments), ("customers", customers)):
        df.to_csv(clean / f"{name}.csv", index=False)
    charts.draw_all(summary, ageing, rates, accuracy, args.images)
    print(outputs["detection"].to_string(index=False))
    print(accuracy.to_string(index=False))
    con.close()


def _score_seed(seed, customers):
    with tempfile.TemporaryDirectory() as tmp:
        write_dataset(tmp, seed, customers)
        con = run_pipeline(Path(tmp) / "raw")
        scores = evaluate.detection(con, tmp).assign(seed=seed), evaluate.kpi_accuracy(con, tmp).assign(seed=seed)
        con.close()
    return scores


def stability(args):
    """Repeat the evaluation on datasets that were not used while writing the rules."""
    seeds = range(1, args.runs + 1)
    with ProcessPoolExecutor(max_workers=min(args.runs, os.cpu_count() or 1)) as pool:
        found, errors = zip(*pool.map(_score_seed, seeds, [args.customers] * args.runs))
    g = pd.concat(found).groupby("check", sort=False)
    out = g[["planted", "flagged", "correct"]].sum()
    out["precision_pct"] = (100 * out.correct / out.flagged).round(1)
    out["recall_pct"] = (100 * out.correct / out.planted).round(1)
    out["lowest_precision_pct"], out["lowest_recall_pct"] = g.precision_pct.min(), g.recall_pct.min()
    reports = Path(args.reports)
    reports.mkdir(parents=True, exist_ok=True)
    out.reset_index().to_csv(reports / "stability.csv", index=False)
    e = pd.concat(errors)
    e[["raw_error", "cleaned_error"]] = e[["raw_error", "cleaned_error"]].abs()
    err = e.groupby("kpi", sort=False)[["raw_error", "cleaned_error"]].mean().round(2).reset_index()
    err.to_csv(reports / "stability_kpi_error.csv", index=False)
    print(out.to_string())
    print(err.to_string(index=False))


def main():
    p = argparse.ArgumentParser(prog="billing_dq")
    p.add_argument("command", choices=["run", "stability"])
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--customers", type=int, default=1500)
    p.add_argument("--runs", type=int, default=5, help="datasets to test in 'stability'")
    p.add_argument("--data", default="data")
    p.add_argument("--reports", default="reports")
    p.add_argument("--images", default="docs/images")
    args = p.parse_args()
    {"run": run, "stability": stability}[args.command](args)


if __name__ == "__main__":
    main()
