"""Score the checks against the planted errors. The pipeline never reads these files."""
from pathlib import Path

import pandas as pd

from .kpis import headline
from .validate import read_raw, standardise


def detection(con, data_dir):
    issues = pd.read_sql("SELECT * FROM dq_issues", con)
    seeded = pd.read_csv(Path(data_dir) / "seeded_errors.csv")
    leaks = pd.read_csv(Path(data_dir) / "genuine_leaks.csv").assign(error_type="high_usage")
    seeded = pd.concat([seeded, leaks])
    rows = []
    for kind, g in seeded.groupby("error_type", sort=False):
        want = set(g.record_id)
        got = set(issues.loc[issues.check_name == kind, "record_id"])
        hit = len(want & got)
        rows.append({"check": kind, "planted": len(want), "flagged": len(got), "correct": hit,
                     "missed": len(want) - hit, "false_alarms": len(got) - hit,
                     "precision_pct": round(100 * hit / len(got), 1) if got else None,
                     "recall_pct": round(100 * hit / len(want), 1)})
    return pd.DataFrame(rows)


def kpi_accuracy(con, data_dir):
    """Headline KPIs from raw, cleaned and true data side by side."""
    raw, _ = standardise(read_raw(Path(data_dir) / "raw"))
    true, _ = standardise(read_raw(Path(data_dir) / "truth"))
    out = pd.DataFrame({
        "raw": headline(raw["bills"], raw["payments"]),
        "cleaned": headline(pd.read_sql("SELECT * FROM clean_bills", con), pd.read_sql("SELECT * FROM clean_payments", con)),
        "true": headline(true["bills"], true["payments"]),
    })
    out["raw_error"] = (out.raw - out.true).round(2)
    out["cleaned_error"] = (out.cleaned - out.true).round(2)
    return out.rename_axis("kpi").reset_index()
